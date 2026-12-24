import os
import re
import sys
import json
import asyncio
import threading
from dataclasses import dataclass
from datetime import datetime, date
from typing import Optional, Dict, Any, List, Tuple
from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Header, Request, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel
from loguru import logger

from modules.config import settings, BASE_DIR
from modules.auth import (
    process_google_login,
    complete_totp_verification,
    complete_backup_verification,
    verify_token,
    filter_portfolio_for_user,
    get_user_access,
    create_invitation,
    list_invitations,
    revoke_invitation,
    get_tenant_member_names,
    get_tenant_summary,
)
from modules.ai.copilot import CopilotFactory, GenAIPortfolioCopilot
from modules.models import AggregatedPortfolio
from modules.market_indices import market_indices_service
from modules.tenant_connectors import TenantConnectorFactory, TenantRuntime
from modules.tenant_context import (
    delete_tenant_connection,
    delete_tenant_member,
    get_active_tenant_ids,
    get_tenant_ai_config,
    get_tenant_connections,
    get_tenant_members,
    record_uploaded_document,
    resolve_tenant_storage_paths,
    upsert_tenant_ai_config,
    upsert_tenant_connection,
    upsert_tenant_member,
)
from modules.history_store import (
    get_next_eod_snapshot_delta_seconds,
    record_manual_audit_safe,
    record_snapshot_safe,
)

app = FastAPI(
    title="GenAI Dynamic Portfolio Aggregator API",
    version="1.0.0",
    description="REST backend for multi-broker portfolio ingestion and Gemini Copilot",
    docs_url="/docs" if settings.ENABLE_API_DOCS else None,
    redoc_url="/redoc" if settings.ENABLE_API_DOCS else None,
    openapi_url="/openapi.json" if settings.ENABLE_API_DOCS else None,
)

# Enable CORS for local Vite dev server
_allowed_origins_env = os.getenv("ALLOWED_ORIGINS", "").strip()
_cors_origins = [o.strip() for o in _allowed_origins_env.split(",") if o.strip()] if _allowed_origins_env else ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PUBLIC_PATHS = {
    "/api/auth/config",
    "/api/auth/google",
    "/api/auth/totp/verify",
    "/api/auth/backup/verify",
    "/api/health",
    "/api/proxy/pdf",
    "/api/market/indices",
}

@app.middleware("http")
async def security_and_auth_middleware(request: Request, call_next):
    path = request.url.path

    # Block Swagger / OpenAPI docs if disabled
    if not settings.ENABLE_API_DOCS and path in ("/docs", "/redoc", "/openapi.json"):
        return JSONResponse(status_code=404, content={"detail": "Not found"})

    # Protect all private /api/ endpoints behind verified JWT session token
    if settings.GOOGLE_CLIENT_ID and path.startswith("/api/"):
        if path not in PUBLIC_PATHS:
            auth_header = request.headers.get("Authorization")
            if not auth_header or not auth_header.startswith("Bearer "):
                return JSONResponse(status_code=401, content={"detail": "Authentication required"})
            token = auth_header.split(" ", 1)[1]
            payload = verify_token(token)
            if not payload or payload.get("type") != "session":
                return JSONResponse(status_code=401, content={"detail": "Session expired or invalid"})
            request.state.user = payload

    return await call_next(request)

# Per-tenant cached runtime and portfolio state
@dataclass
class _TenantCacheEntry:
    runtime: TenantRuntime
    portfolio: Optional[AggregatedPortfolio] = None
    last_sync_date: Optional[date] = None
    last_sync_time: Optional[datetime] = None


_tenant_registry_lock = threading.Lock()
_tenant_locks: Dict[str, threading.Lock] = {}
_tenant_entries: Dict[str, _TenantCacheEntry] = {}


def _get_tenant_lock(tenant_id: str) -> threading.Lock:
    with _tenant_registry_lock:
        if tenant_id not in _tenant_locks:
            _tenant_locks[tenant_id] = threading.Lock()
        return _tenant_locks[tenant_id]


def _get_tenant_entry(tenant_id: Optional[str] = None, reload_runtime: bool = False) -> _TenantCacheEntry:
    tid = tenant_id or settings.DEFAULT_TENANT_ID
    lock = _get_tenant_lock(tid)
    with lock:
        entry = _tenant_entries.get(tid)
        if entry is None or reload_runtime:
            rt = TenantConnectorFactory.for_tenant(tid)
            if entry is None:
                entry = _TenantCacheEntry(runtime=rt)
                _tenant_entries[tid] = entry
            else:
                entry.runtime = rt
                entry.portfolio = None
                entry.last_sync_date = None
                entry.last_sync_time = None
        return entry


def invalidate_tenant_cache(tenant_id: Optional[str] = None, reload_runtime: bool = False) -> None:
    if tenant_id is None:
        with _tenant_registry_lock:
            tids = list(_tenant_entries.keys())
        for tid in tids:
            invalidate_tenant_cache(tid, reload_runtime=reload_runtime)
        return
    lock = _get_tenant_lock(tenant_id)
    with lock:
        if reload_runtime:
            _tenant_entries.pop(tenant_id, None)
        else:
            entry = _tenant_entries.get(tenant_id)
            if entry is not None:
                entry.portfolio = None
                entry.last_sync_date = None
                entry.last_sync_time = None


def get_or_sync_portfolio(
    tenant_id: Optional[str] = None,
    force: bool = False,
    snapshot_note: Optional[str] = None,
) -> AggregatedPortfolio:
    tid = tenant_id or settings.DEFAULT_TENANT_ID
    lock = _get_tenant_lock(tid)
    with lock:
        entry = _tenant_entries.get(tid)
        if entry is None:
            entry = _TenantCacheEntry(runtime=TenantConnectorFactory.for_tenant(tid))
            _tenant_entries[tid] = entry

        now = datetime.now()
        is_expired = (
            entry.portfolio is None
            or entry.last_sync_date != now.date()
            or (entry.last_sync_time and (now - entry.last_sync_time).total_seconds() > 900)
        )
        if is_expired or force:
            logger.info(f"Syncing portfolio for tenant {tid[:8]} across configured connectors...")
            entry.portfolio = entry.runtime.aggregator.sync_all()
            entry.last_sync_date = now.date()
            entry.last_sync_time = now
            record_snapshot_safe(
                entry.portfolio,
                tenant_id=tid,
                notes=snapshot_note or ("forced_sync" if force else "auto_sync"),
            )
        return entry.portfolio


@app.on_event("startup")
async def schedule_periodic_tasks():
    """Background tasks for rolling token renewal and health maintenance across active tenants."""
    async def dhan_auto_renewal_loop():
        await asyncio.sleep(15)
        while True:
            for tid in get_active_tenant_ids():
                try:
                    rt = _get_tenant_entry(tid).runtime
                    if rt.dhan.is_configured() and rt.dhan.check_and_renew_token():
                        logger.success(f"[Dhan Auto-Renewal] Rolled over access token for tenant {tid[:8]}.")
                        get_or_sync_portfolio(tenant_id=tid, force=True)
                except Exception as e:
                    logger.error(f"[Dhan Auto-Renewal] Periodic check error for tenant {tid[:8]}: {e}")
            await asyncio.sleep(3600)

    def _sync_amfi_nav_data(force_refresh: bool = True) -> None:
        from modules.amfi import load_amfi_navs, load_amfi_nav_history
        load_amfi_navs(force_refresh=force_refresh)
        load_amfi_nav_history(force_refresh=force_refresh)

    async def amfi_auto_refresh_loop():
        await asyncio.sleep(20)
        try:
            from modules.amfi import CACHE_FILE, HISTORY_CACHE_FILE, is_amfi_cache_fresh
            if not is_amfi_cache_fresh(CACHE_FILE) or not is_amfi_cache_fresh(HISTORY_CACHE_FILE):
                logger.info("[AMFI Scheduler] Startup catch-up: AMFI cache missed latest milestone. Refreshing now...")
                _sync_amfi_nav_data(force_refresh=True)
                for tid in get_active_tenant_ids():
                    get_or_sync_portfolio(tenant_id=tid, force=True)
                logger.success("[AMFI Scheduler] Startup catch-up synced fresh NAVs and warmed tenant caches.")
        except Exception as e:
            logger.error(f"[AMFI Scheduler] Startup catch-up error: {e}")

        while True:
            try:
                from modules.amfi import get_next_milestone_delta_seconds
                sleep_secs = get_next_milestone_delta_seconds()
                hrs = sleep_secs / 3600
                logger.info(f"[AMFI Scheduler] Next NAV sync milestone in {hrs:.2f} hours (02:01, 14:01, or 22:31 IST).")
                await asyncio.sleep(sleep_secs)

                logger.info("[AMFI Scheduler] Milestone reached! Refreshing AMFI NAVs & historical changes...")
                _sync_amfi_nav_data(force_refresh=True)
                for tid in get_active_tenant_ids():
                    get_or_sync_portfolio(tenant_id=tid, force=True)
                logger.success("[AMFI Scheduler] Successfully synced fresh NAVs and warmed tenant caches.")
            except Exception as e:
                logger.error(f"[AMFI Scheduler] Periodic sync error: {e}")
                await asyncio.sleep(300)

    async def paasa_auto_refresh_loop():
        await asyncio.sleep(30)
        while True:
            try:
                from modules.connectors.paasa import get_next_paasa_sync_delta_seconds
                sleep_secs = get_next_paasa_sync_delta_seconds()
                hrs = sleep_secs / 3600
                logger.info(f"[Paasa/IBKR Scheduler] Next daily Flex Statement sync milestone in {hrs:.2f} hours (at 05:32 AM IST).")
                await asyncio.sleep(sleep_secs)

                for tid in get_active_tenant_ids():
                    try:
                        rt = _get_tenant_entry(tid).runtime
                        if not rt.paasa.is_configured():
                            continue
                        success = False
                        for attempt in range(1, 4):
                            rt.paasa.sync_flex_statement(force=True)
                            if rt.paasa.last_sync_status == "success":
                                success = True
                                break
                            logger.warning(
                                f"[Paasa/IBKR Scheduler] Tenant {tid[:8]} attempt {attempt}/3: Statement not ready ({rt.paasa.last_sync_message})."
                            )
                            await asyncio.sleep(300)
                        if success:
                            rt.paasa.get_details(force_reload=True)
                            get_or_sync_portfolio(tenant_id=tid, force=True)
                    except Exception as te:
                        logger.warning(f"[Paasa/IBKR Scheduler] Error for tenant {tid[:8]}: {te}")
            except Exception as e:
                logger.error(f"[Paasa/IBKR Scheduler] Periodic sync error: {e}")
                await asyncio.sleep(600)

    async def eod_snapshot_loop():
        await asyncio.sleep(45)
        while True:
            try:
                sleep_secs = get_next_eod_snapshot_delta_seconds(hour=15, minute=45)
                hrs = sleep_secs / 3600
                logger.info(f"[History Snapshot Scheduler] Next daily EOD snapshot in {hrs:.2f} hours (at 15:45 IST).")
                await asyncio.sleep(sleep_secs)

                logger.info("[History Snapshot Scheduler] 15:45 IST reached! Syncing portfolios & recording EOD LIVE_SNAPSHOT...")
                for tid in get_active_tenant_ids():
                    try:
                        get_or_sync_portfolio(tenant_id=tid, force=True, snapshot_note="eod_snapshot")
                    except Exception as te:
                        logger.warning(f"[History Snapshot Scheduler] Snapshot failed for tenant {tid[:8]}: {te}")
                logger.success("[History Snapshot Scheduler] Recorded daily EOD portfolio snapshots.")
            except Exception as e:
                logger.error(f"[History Snapshot Scheduler] Periodic snapshot error: {e}")
                await asyncio.sleep(600)

    asyncio.create_task(dhan_auto_renewal_loop())
    asyncio.create_task(amfi_auto_refresh_loop())
    asyncio.create_task(paasa_auto_refresh_loop())
    asyncio.create_task(eod_snapshot_loop())


class ChatRequest(BaseModel):
    prompt: str
    model: Optional[str] = "auto"


class FundAnalysisRequest(BaseModel):
    fund_name: str
    isin: Optional[str] = None
    model: Optional[str] = "gemini-3.5-flash"


class DocumentAnalysisRequest(BaseModel):
    url: str
    symbol: str
    company_name: str
    quarter: Optional[str] = None
    doc_type: Optional[str] = "OUTCOME"
    model: Optional[str] = "gemini-3.5-flash"
    custom_question: Optional[str] = None


class ChatResponse(BaseModel):
    reply: str
    model: Optional[str] = None
    provider: Optional[str] = None


class GoogleLoginRequest(BaseModel):
    id_token: str
    invite_token: Optional[str] = None


class TotpVerifyRequest(BaseModel):
    pre_auth_token: str
    code: str


class BackupVerifyRequest(BaseModel):
    pre_auth_token: str
    backup_code: str


class AdminInviteRequest(BaseModel):
    email: str
    proposed_tenant_name: Optional[str] = None
    expires_hours: int = 72


class TenantInviteRequest(BaseModel):
    email: str
    allowed_member_ids: Optional[List[str]] = None
    role: str = "member"
    expires_hours: int = 72


def _get_tenant_id(user: Optional[Dict[str, Any]]) -> str:
    return str((user or {}).get("tenant_id") or settings.DEFAULT_TENANT_ID)


def _require_authenticated_user(authorization: Optional[str] = None) -> Dict[str, Any]:
    """Require a valid JWT session even when GOOGLE_CLIENT_ID is unset in tests/dev."""
    if not authorization or not isinstance(authorization, str) or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentication required")
    token = authorization.split(" ", 1)[1]
    payload = verify_token(token)
    if not payload or payload.get("type") != "session":
        raise HTTPException(status_code=401, detail="Session expired or invalid")
    return payload


def _get_request_user(authorization: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Helper to authenticate request and return payload if authenticated."""
    if not authorization or not isinstance(authorization, str) or not authorization.startswith("Bearer "):
        if settings.GOOGLE_CLIENT_ID:
            raise HTTPException(status_code=401, detail="Authentication required")
        return None
    token = authorization.split(" ", 1)[1]
    payload = verify_token(token)
    if not payload or payload.get("type") != "session":
        if settings.GOOGLE_CLIENT_ID:
            raise HTTPException(status_code=401, detail="Session expired or invalid")
        return None
    return payload


def _is_scoped_user(user: Optional[Dict[str, Any]]) -> bool:
    if not user:
        return False
    allowed = user.get("allowed_owners") or ["*"]
    return "*" not in allowed


def _require_full_household_access(authorization: Optional[str] = None) -> Tuple[Optional[Dict[str, Any]], str]:
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    if user and (
        _is_scoped_user(user)
        or (not user.get("is_platform_admin") and user.get("role") not in ("tenant_admin", "super_admin"))
    ):
        raise HTTPException(status_code=403, detail="Admin or full-household access required.")
    return user, tid


def _ensure_source_access(user: Optional[Dict[str, Any]], tid: str, source_name: str) -> None:
    if not _is_scoped_user(user):
        return
    portfolio = get_or_sync_portfolio(tenant_id=tid, force=False)
    scoped = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
    src_upper = source_name.upper()
    has_src = any(
        str(getattr(h.source, "value", h.source)).upper() == src_upper
        for h in scoped.holdings
    )
    if not has_src:
        raise HTTPException(status_code=403, detail=f"Access denied to {source_name} details.")


@app.get("/api/auth/config")
def get_auth_config():
    """Return public auth config needed by frontend (Google Client ID)."""
    return {
        "google_client_id": settings.GOOGLE_CLIENT_ID,
        "auth_enabled": bool(settings.GOOGLE_CLIENT_ID),
        "invite_only": settings.INVITE_ONLY,
    }


@app.post("/api/auth/google")
def auth_google_login(req: GoogleLoginRequest):
    """Verify Google token, validate account or invitation, return 2FA requirement."""
    res = process_google_login(req.id_token, invite_token=req.invite_token)
    if not res.get("success"):
        raise HTTPException(status_code=403, detail=res.get("error", "Google authentication failed"))
    return res


@app.post("/api/auth/totp/verify")
def auth_verify_totp(req: TotpVerifyRequest):
    """Verify 6-digit Authenticator TOTP code and issue session token."""
    res = complete_totp_verification(req.pre_auth_token, req.code)
    if not res.get("success"):
        raise HTTPException(status_code=400, detail=res.get("error", "Invalid Authenticator code"))
    return res


@app.post("/api/auth/backup/verify")
def auth_verify_backup(req: BackupVerifyRequest):
    """Verify emergency backup code and issue session token."""
    res = complete_backup_verification(req.pre_auth_token, req.backup_code)
    if not res.get("success"):
        raise HTTPException(status_code=400, detail=res.get("error", "Invalid backup code"))
    return res


@app.get("/api/auth/me")
def auth_me(authorization: Optional[str] = Header(None)):
    """Validate session token and return authenticated user + tenant context."""
    user = _require_authenticated_user(authorization)
    tid = _get_tenant_id(user)
    tenant_info = get_tenant_summary(tid)
    return {
        "user_id": user.get("user_id", ""),
        "tenant_id": tid,
        "email": user.get("sub"),
        "name": user.get("name"),
        "picture": user.get("picture"),
        "role": user.get("role"),
        "is_platform_admin": bool(user.get("is_platform_admin", False)),
        "allowed_member_ids": user.get("allowed_member_ids", user.get("allowed_owners", ["*"])),
        "allowed_owners": user.get("allowed_owners", ["*"]),
        "tenant": tenant_info,
    }


@app.post("/api/admin/invitations")
def admin_create_tenant_invite(
    req: AdminInviteRequest,
    authorization: Optional[str] = Header(None),
):
    """Platform-admin endpoint to invite a new household/tenant admin."""
    user = _require_authenticated_user(authorization)
    try:
        invite = create_invitation(
            invited_by_user=user,
            email=req.email,
            invite_type="new_tenant",
            proposed_tenant_name=req.proposed_tenant_name,
            expires_hours=req.expires_hours,
        )
        return {"status": "success", "invitation": invite}
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@app.get("/api/admin/invitations")
def admin_list_tenant_invites(authorization: Optional[str] = Header(None)):
    """Platform-admin endpoint to list all platform invitations."""
    user = _require_authenticated_user(authorization)
    if not user.get("is_platform_admin"):
        raise HTTPException(status_code=403, detail="Platform admin access required.")
    return {"invitations": list_invitations()}


@app.post("/api/tenant/invitations")
def tenant_create_member_invite(
    req: TenantInviteRequest,
    authorization: Optional[str] = Header(None),
):
    """Tenant-admin endpoint to invite a member into the caller's household."""
    user = _require_authenticated_user(authorization)
    try:
        invite = create_invitation(
            invited_by_user=user,
            email=req.email,
            invite_type="join_tenant",
            allowed_member_ids=req.allowed_member_ids,
            role=req.role,
            expires_hours=req.expires_hours,
        )
        return {"status": "success", "invitation": invite}
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@app.get("/api/tenant/invitations")
def tenant_list_member_invites(authorization: Optional[str] = Header(None)):
    """List pending and accepted invitations for the caller's tenant."""
    user = _require_authenticated_user(authorization)
    if not user.get("is_platform_admin") and user.get("role") not in ("tenant_admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Tenant admin access required.")
    tid = _get_tenant_id(user)
    return {"invitations": list_invitations(tenant_id=tid)}


@app.delete("/api/invitations/{invite_id}")
def delete_invitation_api(invite_id: str, authorization: Optional[str] = Header(None)):
    """Revoke an unaccepted invitation within the caller's scope."""
    user = _require_authenticated_user(authorization)
    if not user.get("is_platform_admin") and user.get("role") not in ("tenant_admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Admin access required.")
    try:
        removed = revoke_invitation(
            invite_id,
            caller_tenant_id=_get_tenant_id(user),
            is_platform_admin=bool(user.get("is_platform_admin")),
        )
        if not removed:
            raise HTTPException(status_code=404, detail="Invitation not found or already accepted.")
        return {"status": "success", "deleted": invite_id}
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "multi_tenant": True,
    }


@app.get("/api/market/indices")
def get_market_indices(force_refresh: bool = False):
    """Retrieve live global market benchmark indices & commodities."""
    try:
        return market_indices_service.get_indices(force_refresh=force_refresh)
    except Exception as e:
        logger.error(f"Error fetching market indices: {e}")
        return {
            "status": "error",
            "error": str(e),
            "indices": [],
        }


@app.get("/api/portfolio")
def get_portfolio(authorization: Optional[str] = Header(None)):
    """Retrieve aggregated portfolio holdings and metrics (scoped by tenant & user RBAC)."""
    try:
        user = _get_request_user(authorization)
        tid = _get_tenant_id(user)
        portfolio = get_or_sync_portfolio(tenant_id=tid)
        if user:
            portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
        return portfolio.model_dump()
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching portfolio: {e}")
        raise HTTPException(status_code=500, detail=str(e))


def _force_refresh_amfi_best_effort() -> None:
    """Refresh live AMFI NAV & history caches on manual sync without blocking broker fetches on error."""
    try:
        from modules.amfi import load_amfi_navs, load_amfi_nav_history
        load_amfi_navs(force_refresh=True)
        load_amfi_nav_history(force_refresh=True)
    except Exception as ae:
        logger.warning(f"[AMFI] Best-effort manual NAV refresh failed: {ae}")


def _refresh_live_market_sources(tenant_id: Optional[str] = None) -> None:
    """Force live quote & NAV reloads for external market-fed connectors (INDmoney, Paasa, AMFI)."""
    rt = _get_tenant_entry(tenant_id).runtime
    for label, fn in (
        ("INDmoney", lambda: rt.indmoney.fetch_holdings(force_reload=True)),
        ("Paasa", lambda: rt.paasa.fetch_holdings(force_reload=True)),
    ):
        try:
            fn()
        except Exception as qe:
            logger.warning(f"[{label}] Best-effort live quote refresh failed: {qe}")
    _force_refresh_amfi_best_effort()


@app.post("/api/portfolio/refresh")
def refresh_portfolio(authorization: Optional[str] = Header(None)):
    """Force an active resync across all broker accounts and live market quotes (scoped by tenant & user RBAC)."""
    try:
        user, tid = _require_full_household_access(authorization)
        _refresh_live_market_sources(tenant_id=tid)
        portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
        if user:
            portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
        return portfolio.model_dump()
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error refreshing portfolio: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/portfolio/refresh-quotes")
def refresh_quotes_endpoint(authorization: Optional[str] = Header(None)):
    """Fast dedicated endpoint to refresh real-time market quotes (US Stocks, UCITS, AMFI MFs & live prices)."""
    try:
        user = _get_request_user(authorization)
        tid = _get_tenant_id(user)
        _refresh_live_market_sources(tenant_id=tid)
        portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
        if user:
            portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
        return portfolio.model_dump()
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error refreshing live quotes: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/tax/harvesting-summary")
def get_tax_harvesting_summary(
    owner: Optional[str] = Query("ALL"),
    fy: Optional[str] = Query("2026-2027"),
    force: bool = Query(False),
    authorization: Optional[str] = Header(None)
):
    """
    Computes tax-loss and capital gains harvesting plan for FY 2026-27.
    Tracks Rs 1.25L LTCG exemption, tax-loss harvesting offsets, and 365-day aging watchlist.
    """
    try:
        user = _get_request_user(authorization)
        tid = _get_tenant_id(user)
        portfolio = get_or_sync_portfolio(tenant_id=tid, force=force)
        if user:
            portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))

        eff_owner = owner
        if _is_scoped_user(user):
            allowed = user.get("allowed_owners") or []
            allowed_l = {o.lower(): o for o in allowed}
            if not eff_owner or eff_owner.upper() == "ALL" or eff_owner.lower() not in allowed_l:
                eff_owner = allowed[0] if len(allowed) == 1 else "ALL"
            else:
                eff_owner = allowed_l[eff_owner.lower()]

        member_aliases = {m["display_name"]: m.get("match_aliases", []) for m in get_tenant_members(tid)}
        from modules.tax_planner import compute_tax_harvesting_plan
        plan = compute_tax_harvesting_plan(
            portfolio,
            owner_filter=eff_owner,
            fy=fy,
            tenant_id=tid,
            member_aliases=member_aliases or None,
        )
        return plan
    except Exception as e:
        logger.error(f"[Tax Planner] Error generating tax plan: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/holding/transactions")
def get_holding_transactions_endpoint(
    identifier: str,
    folio: Optional[str] = None,
    authorization: Optional[str] = Header(None),
):
    """Retrieve full transaction ledger with per-transaction P&L and XIRR for a specific holding."""
    try:
        user = _get_request_user(authorization)
        tid = _get_tenant_id(user)
        if _is_scoped_user(user):
            scoped_p = filter_portfolio_for_user(get_or_sync_portfolio(tenant_id=tid), user.get("allowed_owners", ["*"]))
            id_up = (identifier or "").strip().upper()
            matched_scoped = any(
                id_up in {
                    str(h.holding_id or "").upper(),
                    str(h.symbol or "").upper(),
                    str(h.isin or "").upper(),
                    str(h.name or "").upper(),
                }
                for h in scoped_p.holdings
            )
            if not matched_scoped:
                raise HTTPException(status_code=403, detail="Access denied to holding transactions.")
        rt = _get_tenant_entry(tid).runtime

        if "PAASA" in identifier.upper() or "PAISA" in identifier.upper():
            res = rt.paasa.get_transactions_for_holding(identifier)
            if res:
                return res
        if "INDMONEY" in identifier.upper():
            res = rt.indmoney.get_transactions_for_holding(identifier)
            if res:
                return res
        pran_env = os.getenv("NPS_PRAN", "").strip()
        is_nps_ident = (
            "NPS" in identifier.upper()
            or (pran_env and pran_env in identifier)
            or identifier.startswith("SM00")
            or any(identifier.upper().endswith(suffix) for suffix in ["-TI", "-TII", "-T1", "-T2"])
            or any(k in identifier.upper() for k in ["HDFC-", "TATA-", "UTI-", "ICICI-", "SBI-", "KOTAK-"])
            or (folio and any(k in str(folio).upper() for k in ["PRAN", "TIER"]))
        )
        if is_nps_ident:
            res = rt.nps.get_transactions_for_holding(identifier, folio)
            if res:
                return res
        if "INSURANCE" in identifier.upper():
            details = rt.insurance.get_details()
            if details:
                txns = [
                    {
                        "date": details.get("as_of_date", "21-Oct-2026"),
                        "type": "POLICY VALUATION",
                        "amount": details.get("computed_invested_value", details.get("invested_amount", 1088564.0)),
                        "units": details.get("computed_current_value", details.get("baseline_amount", 1088564.0)),
                        "units_remaining": details.get("computed_current_value", details.get("baseline_amount", 1088564.0)),
                        "nav": 1.0,
                        "status": "BUY",
                        "current_value": details.get("computed_current_value", details.get("baseline_amount", 1088564.0)),
                        "pnl": details.get("total_gain", 0.0),
                        "pnl_percentage": details.get("total_gain_pct", 0.0),
                        "xirr_percentage": details.get("annual_rate", 6.0),
                        "balance_units": details.get("computed_current_value", details.get("baseline_amount", 1088564.0)),
                        "description": f"Consolidated Policies: {details.get('provider', 'LIC, Tata & Max Life')} @ {details.get('annual_rate', 6.0)}% annual bonus/growth. Accrued growth: ?{details.get('accrued_growth', 0):,.2f}.",
                        "holding_days": details.get("days_elapsed", 0),
                        "gain_type": "EXEMPT / TRADITIONAL BONUS",
                        "tax_rate": 0.0,
                        "tax_payable": 0.0,
                        "capital_loss": 0.0,
                    }
                ]
                return {
                    "holding_id": details.get("holding_id", "INSURANCE:POLICIES:CONSOLIDATED"),
                    "scheme_name": details.get("name", "Life Insurance Policies (LIC, Tata & Max Life)"),
                    "amc": details.get("provider", "LIC, Tata & Max Life"),
                    "folio": f"Provider: {details.get('provider', 'LIC, Tata & Max Life')}",
                    "current_nav": 1.0,
                    "total_units": details.get("computed_current_value", details.get("baseline_amount", 1088564.0)),
                    "total_cost": details.get("computed_invested_value", details.get("invested_amount", 1088564.0)),
                    "total_current_value": details.get("computed_current_value", details.get("baseline_amount", 1088564.0)),
                    "overall_pnl": details.get("total_gain", 0.0),
                    "overall_pnl_percentage": details.get("total_gain_pct", 0.0),
                    "total_transactions": 1,
                    "total_buys": 1,
                    "total_sells": 0,
                    "is_insurance": True,
                    "insurance_details": details,
                    "transactions": txns,
                }

        if "CASH" in identifier.upper():
            details = rt.cash.get_details()
            if details:
                txns = [
                    {
                        "date": details.get("as_of_date", "21-Oct-2026"),
                        "type": "BANK BALANCE",
                        "amount": details.get("computed_invested_value", details.get("invested_amount", 1200000.0)),
                        "units": details.get("computed_current_value", details.get("baseline_amount", 1200000.0)),
                        "units_remaining": details.get("computed_current_value", details.get("baseline_amount", 1200000.0)),
                        "nav": 1.0,
                        "status": "BUY",
                        "current_value": details.get("computed_current_value", details.get("baseline_amount", 1200000.0)),
                        "pnl": details.get("total_gain", 0.0),
                        "pnl_percentage": details.get("total_gain_pct", 0.0),
                        "xirr_percentage": details.get("annual_rate", 2.5),
                        "balance_units": details.get("computed_current_value", details.get("baseline_amount", 1200000.0)),
                        "description": f"Liquid Bank Accounts: {details.get('account_type', 'Savings')} @ {details.get('annual_rate', 2.5)}% interest. Accrued interest: ?{details.get('accrued_interest', 0):,.2f}.",
                        "holding_days": details.get("days_elapsed", 0),
                        "gain_type": "INTEREST INCOME",
                        "tax_rate": 0.0,
                        "tax_payable": 0.0,
                        "capital_loss": 0.0,
                    }
                ]
                return {
                    "holding_id": details.get("holding_id", "CASH:BANK:SAVINGS"),
                    "scheme_name": details.get("name", "Liquid Bank Savings"),
                    "amc": details.get("account_type", "Liquid Bank Reserves"),
                    "folio": f"Type: {details.get('account_type', 'Savings')}",
                    "current_nav": 1.0,
                    "total_units": details.get("computed_current_value", details.get("baseline_amount", 1200000.0)),
                    "total_cost": details.get("computed_invested_value", details.get("invested_amount", 1200000.0)),
                    "total_current_value": details.get("computed_current_value", details.get("baseline_amount", 1200000.0)),
                    "overall_pnl": details.get("total_gain", 0.0),
                    "overall_pnl_percentage": details.get("total_gain_pct", 0.0),
                    "total_transactions": 1,
                    "total_buys": 1,
                    "total_sells": 0,
                    "is_cash": True,
                    "cash_details": details,
                    "transactions": txns,
                }

        if "GRATUITY" in identifier.upper():
            details = rt.gratuity.get_details()
            if details:
                txns = [
                    {
                        "date": details.get("as_of_date", "21-Oct-2026"),
                        "type": "ACCRUED BENEFIT",
                        "amount": details.get("current_value", 2000000.0),
                        "units": details.get("current_value", 2000000.0),
                        "units_remaining": details.get("current_value", 2000000.0),
                        "nav": 1.0,
                        "status": "BUY",
                        "current_value": details.get("current_value", 2000000.0),
                        "pnl": 0.0,
                        "pnl_percentage": 0.0,
                        "xirr_percentage": None,
                        "balance_units": details.get("current_value", 2000000.0),
                        "description": "Accrued Statutory Gratuity: 24+ yrs continuous service at TCS. Section 10(10) Tax-Exempt up to ₹20L.",
                        "holding_days": 8800,
                        "gain_type": "EXEMPT (Sec 10(10))",
                        "tax_rate": 0.0,
                        "tax_payable": 0.0,
                        "capital_loss": 0.0,
                    }
                ]
                return {
                    "holding_id": details.get("holding_id", "GRATUITY:PRIMARY"),
                    "scheme_name": details.get("name", "Statutory Gratuity Benefit"),
                    "amc": details.get("organization", "Employer Gratuity Trust"),
                    "folio": f"Emp #{details.get('employee_no', 'PRIMARY')} | DOJ: {details.get('doj', 'N/A')}",
                    "current_nav": 1.0,
                    "total_units": details.get("current_value", 2000000.0),
                    "total_cost": details.get("invested_value", 2000000.0),
                    "total_current_value": details.get("current_value", 2000000.0),
                    "overall_pnl": 0.0,
                    "overall_pnl_percentage": 0.0,
                    "total_transactions": 1,
                    "total_buys": 1,
                    "total_sells": 0,
                    "is_gratuity": True,
                    "gratuity_details": details,
                    "transactions": txns,
                }

        if "PPF" in identifier.upper():
            details = rt.ppf.get_details(identifier=identifier, force_reload=True)
            if details:
                txns = []
                for t in details.get("transactions", []):
                    is_wdl = t["type"] == "WITHDRAWAL"
                    is_int = t["type"] == "INTEREST"
                    txns.append({
                        "date": t["date"],
                        "type": t["type"],
                        "amount": round(t["amount"], 2),
                        "units": round(t["amount"], 2),
                        "units_remaining": round(t["balance"], 2),
                        "nav": 1.0,
                        "status": "SOLD" if is_wdl else "BUY",
                        "current_value": round(t["balance"], 2),
                        "pnl": round(t["amount"] if is_int else 0.0, 2),
                        "pnl_percentage": 0.0,
                        "xirr_percentage": details.get("fund_xirr"),
                        "balance_units": round(t["balance"], 2),
                        "description": t["desc"],
                        "holding_days": 365,
                        "gain_type": "EXEMPT (Sec 10(11))",
                        "tax_rate": 0.0,
                        "tax_payable": 0.0,
                        "capital_loss": 0.0,
                    })
                owner_label = details.get("owner", "Family Member")
                return {
                    "holding_id": f"PPF:SBI:{details['account_no']}",
                    "scheme_name": f"Public Provident Fund ({owner_label} - SBI PPF)",
                    "amc": details["bank_name"],
                    "folio": f"A/C: {details['account_no']} ({owner_label}) | Branch: {details['branch_name']}",
                    "current_nav": 1.0,
                    "total_units": details["closing_balance"],
                    "total_cost": details["total_invested"],
                    "total_current_value": details["closing_balance"],
                    "overall_pnl": details["total_interest_earned"],
                    "overall_pnl_percentage": round((details["total_interest_earned"] / details["total_invested"] * 100.0), 2),
                    "total_transactions": len(txns),
                    "total_buys": len([x for x in txns if x['status'] == 'BUY']),
                    "total_sells": len([x for x in txns if x['status'] == 'SOLD']),
                    "is_ppf": True,
                    "ppf_details": details,
                    "transactions": txns,
                }

        if "SUPERANNUATION" in identifier.upper() or "SAF" in identifier.upper():
            details = rt.saf.get_details()
            if details:
                txns = []
                for m in reversed(details.get("current_fy_monthly", [])):
                    txns.append({
                        "date": m["date"],
                        "type": f"MONTHLY CONTRIBUTION ({m['month']})",
                        "amount": round(m["contribution"], 2),
                        "units": round(m["contribution"], 2),
                        "units_remaining": round(m["contribution"], 2),
                        "nav": 1.0,
                        "status": "BUY",
                        "current_value": round(m["contribution"], 2),
                        "pnl": 0.0,
                        "pnl_percentage": 0.0,
                        "xirr_percentage": 8.68,
                        "balance_units": round(details["closing_balance"], 2),
                        "description": f"{m['month']}: Employer Superannuation Contribution ₹{m['contribution']:,.0f}",
                        "holding_days": 30,
                        "gain_type": "EXEMPT (Sec 10(13))",
                        "tax_rate": 0.0,
                        "tax_payable": 0.0,
                        "capital_loss": 0.0,
                    })
                for yr in reversed(details.get("yearly_records", [])):
                    txns.append({
                        "date": yr["closing_date"],
                        "type": f"ANNUAL CLOSING & INTEREST ({yr['fy']})",
                        "amount": round(yr["contribution"], 2),
                        "units": round(yr["contribution"], 2),
                        "units_remaining": round(yr["closing_balance"], 2),
                        "nav": 1.0,
                        "status": "BUY",
                        "current_value": round(yr["closing_balance"], 2),
                        "pnl": round(yr["interest_credited"], 2),
                        "pnl_percentage": round((yr["interest_credited"] / yr["contribution"] * 100.0) if yr["contribution"] > 0 else 0.0, 2),
                        "xirr_percentage": yr.get("interest_rate"),
                        "balance_units": round(yr["closing_balance"], 2),
                        "description": f"{yr['fy']}: Total Contributed ₹{yr['contribution']:,.0f} | Interest Credited = ₹{yr['interest_credited']:,.0f} | Closing: ₹{yr['closing_balance']:,.0f}" + (" [Back-calculated]" if yr.get("is_backcalculated") else ""),
                        "holding_days": 365,
                        "gain_type": "EXEMPT (Sec 10(13))",
                        "tax_rate": 0.0,
                        "tax_payable": 0.0,
                        "capital_loss": 0.0,
                    })
                return {
                    "holding_id": f"SAF:TCS:{details['employee_no']}",
                    "scheme_name": "TCS Employees' Superannuation Fund (SAF)",
                    "amc": details["trust_name"],
                    "folio": f"Policy: {details['policy_no']} | Mem: {details['membership_id']}",
                    "current_nav": 1.0,
                    "total_units": details["closing_balance"],
                    "total_cost": details["total_invested"],
                    "total_current_value": details["closing_balance"],
                    "overall_pnl": details["total_interest_earned"],
                    "overall_pnl_percentage": round((details["total_interest_earned"] / details["total_invested"] * 100.0), 2),
                    "total_transactions": len(txns),
                    "total_buys": len(txns),
                    "total_sells": 0,
                    "is_saf": True,
                    "saf_details": details,
                    "transactions": txns,
                }

        if "EPF" in identifier.upper():
            details = rt.epf.get_details()
            if details:
                txns = []
                # Monthly for current FY
                for m in reversed(details.get("current_fy_monthly", [])):
                    txns.append({
                        "date": m["date"],
                        "type": f"MONTHLY CONTRIBUTION ({m['month']})",
                        "amount": round(m["total_contribution"], 2),
                        "units": round(m["total_contribution"], 2),
                        "units_remaining": round(m["total_contribution"], 2),
                        "nav": 1.0,
                        "status": "BUY",
                        "current_value": round(m["total_contribution"], 2),
                        "pnl": 0.0,
                        "pnl_percentage": 0.0,
                        "xirr_percentage": 8.25,
                        "balance_units": round(details["closing_balance"], 2),
                        "description": f"{m['month']}: Member ?{m['member_contribution']:,.0f} + Employer ?{m['company_contribution']:,.0f} (EPS: ?{m.get('pension_contribution', 0):,.0f})",
                        "holding_days": 30,
                        "gain_type": "EXEMPT (Sec 10(11))",
                        "tax_rate": 0.0,
                        "tax_payable": 0.0,
                        "capital_loss": 0.0,
                    })
                # Annual historical
                for yr in reversed(details.get("yearly_records", [])):
                    txns.append({
                        "date": yr["closing_date"],
                        "type": f"ANNUAL CLOSING & INTEREST ({yr['fy']})",
                        "amount": round(yr["total_year_contribution"], 2),
                        "units": round(yr["total_year_contribution"], 2),
                        "units_remaining": round(yr["closing_balance"], 2),
                        "nav": 1.0,
                        "status": "BUY",
                        "current_value": round(yr["closing_balance"], 2),
                        "pnl": round(yr["interest_credited"], 2),
                        "pnl_percentage": round((yr["interest_credited"] / yr["total_year_contribution"] * 100.0) if yr["total_year_contribution"] > 0 else 0.0, 2),
                        "xirr_percentage": yr["interest_rate"],
                        "balance_units": round(yr["closing_balance"], 2),
                        "description": f"{yr['fy']}: Total Contributed ?{yr['total_year_contribution']:,.0f} | Interest @ {yr['interest_rate']}% = ?{yr['interest_credited']:,.0f} | Closing: ?{yr['closing_balance']:,.0f}",
                        "holding_days": 365,
                        "gain_type": "EXEMPT (Sec 10(11))",
                        "tax_rate": 0.0,
                        "tax_payable": 0.0,
                        "capital_loss": 0.0,
                    })
                return {
                    "holding_id": f"EPF:TCS:{details['uan']}",
                    "scheme_name": "TCS Employees' Provident Fund (EPF)",
                    "amc": details["trust_name"],
                    "folio": f"UAN: {details['uan']} | PF: {details['pf_no']}",
                    "current_nav": 1.0,
                    "total_units": details["closing_balance"],
                    "total_cost": details["total_invested"],
                    "total_current_value": details["closing_balance"],
                    "overall_pnl": details["total_interest_earned"],
                    "overall_pnl_percentage": round((details["total_interest_earned"] / details["total_invested"] * 100.0), 2),
                    "total_transactions": len(txns),
                    "total_buys": len(txns),
                    "total_sells": 0,
                    "is_epf": True,
                    "epf_details": details,
                    "transactions": txns,
                }

        from modules.xirr import get_holding_transactions_detail
        result = get_holding_transactions_detail(identifier, folio_hint=folio, tenant_id=tid, runtime=rt)
        if not result:
            raise HTTPException(status_code=404, detail=f"No transactions found for: {identifier}")
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching holding transactions: {e}")
        raise HTTPException(status_code=500, detail=str(e))


class KiteTokenRequest(BaseModel):
    request_token: str


@app.get("/api/kite/login-url")
def get_kite_login_url(authorization: Optional[str] = Header(None)):
    user, tid = _require_full_household_access(authorization)
    kite_conn = _get_tenant_entry(tid).runtime.kite
    if not kite_conn or not kite_conn.is_configured():
        raise HTTPException(status_code=400, detail="Zerodha Kite API credentials not configured for this household")
    return {"login_url": kite_conn.get_login_url()}


@app.get("/api/kite/token-status")
def get_kite_token_status(authorization: Optional[str] = Header(None)):
    user, tid = _require_full_household_access(authorization)
    kite_conn = _get_tenant_entry(tid).runtime.kite
    if not kite_conn:
        raise HTTPException(status_code=400, detail="Zerodha Kite connector not initialized")
    return {
        "configured": kite_conn.is_configured(),
        "user_id": kite_conn.user_id,
        "has_totp": bool(kite_conn.user_id and kite_conn.password and kite_conn.totp_seed),
        "status": kite_conn.last_status,
        "holdings_count": kite_conn.last_holdings_count,
        "error": kite_conn.last_error,
        "has_token": bool(kite_conn.access_token),
        "last_synced_at": kite_conn.last_synced_at,
    }


@app.post("/api/kite/renew")
def renew_kite_token(authorization: Optional[str] = Header(None)):
    user, tid = _require_full_household_access(authorization)
    kite_conn = _get_tenant_entry(tid).runtime.kite
    if not kite_conn:
        raise HTTPException(status_code=400, detail="Zerodha Kite connector not initialized")
    token = kite_conn.auto_authenticate()
    if not token:
        raise HTTPException(status_code=400, detail=f"Failed to auto-authenticate with Zerodha: {kite_conn.last_error or 'Check credentials'}")
    portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
    if user:
        portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
    return {
        "status": "success",
        "message": "Zerodha session renewed and live holdings refreshed successfully!",
        "portfolio": portfolio.model_dump(),
    }


@app.post("/api/kite/token")
def set_kite_token(req: KiteTokenRequest, authorization: Optional[str] = Header(None)):
    user, tid = _require_full_household_access(authorization)
    kite_conn = _get_tenant_entry(tid).runtime.kite
    if not kite_conn:
        raise HTTPException(status_code=400, detail="Zerodha Kite connector not initialized")
    token = kite_conn.exchange_request_token(req.request_token.strip())
    if not token:
        raise HTTPException(status_code=400, detail="Failed to exchange Kite request token. Please re-check the token.")
    portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
    if user:
        portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
    return {
        "status": "success",
        "message": "Zerodha Kite authenticated successfully!",
        "portfolio": portfolio.model_dump(),
    }


class DhanTokenRequest(BaseModel):
    access_token: str
    owner: Optional[str] = None


@app.get("/api/dhan/token-status")
def get_dhan_token_status(authorization: Optional[str] = Header(None)):
    user, tid = _require_full_household_access(authorization)
    dhan_conn = _get_tenant_entry(tid).runtime.dhan
    if not dhan_conn:
        raise HTTPException(status_code=400, detail="Dhan connector not initialized")

    accounts_info = []
    for acc in dhan_conn.accounts:
        info = dhan_conn.get_token_expiry_info(acc.access_token)
        accounts_info.append({
            "owner": acc.owner,
            "client_id": acc.client_id,
            "configured": acc.is_configured(),
            "has_totp": bool(acc.pin and acc.totp_secret),
            "expiry_info": info,
        })

    info = dhan_conn.get_token_expiry_info(dhan_conn.access_token)
    return {
        "configured": dhan_conn.is_configured(),
        "client_id": dhan_conn.client_id,
        "status": dhan_conn.last_status,
        "error": dhan_conn.last_error,
        "expiry_info": info,
        "accounts": accounts_info,
    }


@app.post("/api/dhan/token")
def set_dhan_token(req: DhanTokenRequest, authorization: Optional[str] = Header(None)):
    user, tid = _require_full_household_access(authorization)
    rt = _get_tenant_entry(tid).runtime
    dhan_conn = rt.dhan
    if not dhan_conn:
        raise HTTPException(status_code=400, detail="Dhan connector not initialized")
    target_owner = req.owner or rt.default_owner
    ok = dhan_conn.set_access_token(req.access_token, owner=target_owner)
    if not ok and dhan_conn.last_status == "error":
        raise HTTPException(status_code=400, detail=f"Dhan authentication failed: {dhan_conn.last_error}")
    portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
    if user:
        portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
    return {
        "status": "success",
        "message": f"Dhan access token for {target_owner} updated and holdings synced successfully!",
        "portfolio": portfolio.model_dump(),
    }


@app.post("/api/dhan/renew")
def renew_dhan_token(owner: Optional[str] = None, authorization: Optional[str] = Header(None)):
    user, tid = _require_full_household_access(authorization)
    dhan_conn = _get_tenant_entry(tid).runtime.dhan
    if not dhan_conn:
        raise HTTPException(status_code=400, detail="Dhan connector not initialized")
    if owner:
        ok = dhan_conn.renew_token(owner=owner)
    else:
        renewed_any = False
        for acc in dhan_conn.accounts:
            if acc.is_configured():
                if dhan_conn.renew_token(owner=acc.owner):
                    renewed_any = True
        ok = renewed_any
    if not ok:
        raise HTTPException(status_code=400, detail="Failed to renew Dhan tokens.")
    portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
    if user:
        portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
    return {
        "status": "success",
        "message": "Dhan tokens renewed for another 24 hours across all accounts!",
        "portfolio": portfolio.model_dump(),
    }


@app.post("/api/dhan/sync-trades")
def sync_dhan_trades(owner: Optional[str] = None, authorization: Optional[str] = Header(None)):
    """
    Dynamically fetches latest executed trades from DhanHQ API across configured accounts.
    Invalidates in-memory tradebook caches and updates holding-level trade ledgers.
    """
    user, tid = _require_full_household_access(authorization)
    dhan_conn = _get_tenant_entry(tid).runtime.dhan
    if not dhan_conn:
        raise HTTPException(status_code=400, detail="Dhan connector not initialized")

    try:
        results = dhan_conn.fetch_trade_history(owner=owner, force_reload=True)
        try:
            from modules.xirr import invalidate_tradebook_caches
            invalidate_tradebook_caches(tid)
        except Exception:
            pass

        total_trades = sum(len(trades) for trades in results.values())
        return {
            "status": "success",
            "message": f"Successfully synced {total_trades} live trades from DhanHQ API across accounts.",
            "accounts": {k: len(v) for k, v in results.items()}
        }
    except Exception as e:
        logger.error(f"[Dhan API] Error syncing tradebook: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/upload-statement")
async def upload_statement(
    file: UploadFile = File(...),
    password: Optional[str] = Form(None),
    category: Optional[str] = Form("AUTO"),
    owner: Optional[str] = Form(None),
    authorization: Optional[str] = Header(None),
):
    """
    Universal Statement & Tradebook Ingestion Endpoint (per-tenant DATA_DIR storage).
    """
    try:
        user, tid = _require_full_household_access(authorization)
        rt = _get_tenant_entry(tid).runtime
        paths = resolve_tenant_storage_paths(tid)

        contents = await file.read()
        fname = os.path.basename(file.filename or "statement")
        fname_lower = fname.lower()
        cat = (category or "AUTO").upper().strip()
        user_owner = (owner or rt.default_owner).strip()
        members = get_tenant_members(tid)
        matched_member = next((m for m in members if m["display_name"].lower() == user_owner.lower()), None)
        member_id = matched_member["id"] if matched_member else None

        # 1. Zerodha Console Tradebook CSV
        from modules.tradebook_ingestion import is_zerodha_tradebook, ingest_zerodha_tradebook
        if cat in ("ZERODHA", "TRADEBOOK") or fname_lower.endswith((".csv", ".tsv")) or is_zerodha_tradebook(contents):
            try:
                tb_dir = settings.get_tenant_dir(tid, "tradebooks")
                res = ingest_zerodha_tradebook(contents, fname, tradebooks_dir=tb_dir, tenant_id=tid)
                raw_dest = tb_dir / fname
                raw_dest.write_bytes(contents)
                try:
                    record_uploaded_document(
                        tid,
                        doc_type="ZERODHA_TRADEBOOK",
                        original_filename=fname,
                        storage_rel_path=f"tradebooks/{fname}",
                        file_bytes=contents,
                        member_id=member_id,
                    )
                except Exception:
                    pass
                portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
                if user:
                    portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
                return {
                    "status": "success",
                    "category": "ZERODHA",
                    "filename": fname,
                    "message": res["message"],
                    "stats": res,
                    "portfolio": portfolio.model_dump(),
                }
            except Exception as ze:
                logger.error(f"[Tradebook Ingest] Error processing Zerodha CSV: {ze}")
                if cat in ("ZERODHA", "TRADEBOOK") or fname_lower.endswith(".csv"):
                    raise HTTPException(status_code=400, detail=f"Could not parse Zerodha tradebook CSV: {str(ze)}")

        # 2. INDmoney Excel / JSON
        if cat == "INDMONEY" or fname_lower.endswith((".xls", ".xlsx")) or (fname_lower.endswith(".json") and cat == "INDMONEY"):
            save_dir = paths["indmoney"]
            save_dir.mkdir(parents=True, exist_ok=True)
            if fname_lower.endswith(".json"):
                data = json.loads(contents.decode("utf-8-sig"))
                rt.indmoney.update_summary_json(data)
            else:
                dest = save_dir / fname
                dest.write_bytes(contents)
                rt.indmoney.get_order_book_trades(force_reload=True)

            try:
                record_uploaded_document(
                    tid,
                    doc_type="INDMONEY",
                    original_filename=fname,
                    storage_rel_path=f"indmoney/{fname}",
                    file_bytes=contents,
                    member_id=member_id,
                )
            except Exception:
                pass
            portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
            if user:
                portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
            details = rt.indmoney.get_details(force_reload=True)
            return {
                "status": "success",
                "category": "INDMONEY",
                "filename": fname,
                "message": f"Successfully ingested INDmoney {fname}!",
                "details": details,
                "portfolio": portfolio.model_dump(),
            }

        # 3. PDF Ingestion
        if not fname_lower.endswith(".pdf"):
            raise HTTPException(status_code=400, detail=f"Unsupported file format: {fname}. Supported formats: .pdf, .csv, .xlsx, .xls, .json")

        import io
        import pypdf
        first_txt = ""
        tenant_pwds: List[str] = []
        if password and password.strip():
            tenant_pwds.append(password.strip())
        for c in get_tenant_connections(tid, include_secrets=True):
            if str(c.get("source", "")).upper() == "CAMS_IMAP":
                raw_p = (c.get("credentials") or {}).get("cas_pdf_password", "")
                for part in str(raw_p).split(","):
                    if part.strip() and part.strip() not in tenant_pwds:
                        tenant_pwds.append(part.strip())
        if tid == settings.DEFAULT_TENANT_ID:
            for part in (settings.CAS_PDF_PASSWORD or "").split(","):
                if part.strip() and part.strip() not in tenant_pwds:
                    tenant_pwds.append(part.strip())

        try:
            reader = pypdf.PdfReader(io.BytesIO(contents))
            if reader.is_encrypted:
                for test_pwd in tenant_pwds:
                    try:
                        if reader.decrypt(test_pwd):
                            first_txt = (reader.pages[0].extract_text() or "").upper()
                            break
                    except Exception:
                        pass
            else:
                first_txt = (reader.pages[0].extract_text() or "").upper()
        except Exception as pe:
            logger.debug(f"[PDF Reader] Could not inspect text: {pe}")

        # Check for Contract Notes
        if cat == "CONTRACT_NOTE" or "CONTRACT NOTE" in first_txt or "SETTLEMENT NO" in first_txt:
            owner_folder = re.sub(r"[^a-z0-9_-]", "_", user_owner.lower()) or "primary"
            cn_dir = paths["contract_notes"] / owner_folder
            cn_dir.mkdir(parents=True, exist_ok=True)
            dest = cn_dir / fname
            dest.write_bytes(contents)
            logger.success(f"[Contract Notes] Saved uploaded contract note for {owner_folder} to {dest}")
            try:
                record_uploaded_document(
                    tid,
                    doc_type="CONTRACT_NOTE",
                    original_filename=fname,
                    storage_rel_path=f"contract_notes/{owner_folder}/{fname}",
                    file_bytes=contents,
                    member_id=member_id,
                )
            except Exception:
                pass
            try:
                from modules.xirr import invalidate_tradebook_caches
                invalidate_tradebook_caches(tid)
            except Exception:
                pass
            portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
            if user:
                portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
            return {
                "status": "success",
                "category": "CONTRACT_NOTE",
                "filename": fname,
                "message": f"Contract Note for {user_owner} uploaded and reconciled successfully",
                "portfolio": portfolio.model_dump(),
            }

        # NPS
        if cat == "NPS" or "NPS TRANSACTION STATEMENT" in first_txt or ("PRAN" in first_txt and ("PENSION" in first_txt or "CRA" in first_txt)):
            nps_base = paths["nps_statements"]
            nps_base.mkdir(parents=True, exist_ok=True)
            nps_dest = nps_base / fname
            nps_dest.write_bytes(contents)
            logger.success(f"[NPS] Saved uploaded NPS statement to {nps_dest}")
            if tid == settings.DEFAULT_TENANT_ID:
                try:
                    from scripts.build_nps_dataset import build_nps_dataset
                    build_nps_dataset()
                except Exception as nps_b_err:
                    logger.warning(f"[NPS] build_nps_dataset failed: {nps_b_err}")
            try:
                record_uploaded_document(
                    tid,
                    doc_type="NPS_PDF",
                    original_filename=fname,
                    storage_rel_path=f"statements/nps/{fname}",
                    file_bytes=contents,
                    member_id=member_id,
                )
            except Exception:
                pass
            rt.nps._cached_baseline = None
            rt.nps._cached_txns = None
            portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
            if user:
                portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
            return {
                "status": "success",
                "category": "NPS",
                "filename": fname,
                "message": "NPS Transaction Statement uploaded and reconciled successfully",
                "portfolio": portfolio.model_dump(),
            }

        # PPF
        if cat == "PPF" or "PPF" in first_txt or "PUBLIC PROVIDENT" in first_txt:
            ppf_base = paths["ppf"]
            ppf_base.mkdir(parents=True, exist_ok=True)
            ppf_dest = ppf_base / fname
            ppf_dest.write_bytes(contents)
            logger.success(f"[PPF] Saved uploaded PPF statement to {ppf_dest}")
            try:
                record_uploaded_document(
                    tid,
                    doc_type="PPF_PDF",
                    original_filename=fname,
                    storage_rel_path=f"ppf/{fname}",
                    file_bytes=contents,
                    member_id=member_id,
                )
            except Exception:
                pass
            rt.ppf.get_details(force_reload=True)
            portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
            if user:
                portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
            return {
                "status": "success",
                "category": "PPF",
                "filename": fname,
                "message": "PPF Statement uploaded and processed successfully",
                "portfolio": portfolio.model_dump(),
            }

        # SAF (Superannuation)
        if cat == "SAF" or "SUPERANNUATION" in first_txt or "EMPLOYEES' SUPERANNUATION FUND" in first_txt:
            saf_base = paths["superannuation"]
            saf_base.mkdir(parents=True, exist_ok=True)
            if "FINANCIAL YEAR" in first_txt or any(m in fname.upper() for m in ("APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC", "JAN", "FEB", "MAR")):
                monthly_dir = saf_base / "2026-2027"
                monthly_dir.mkdir(parents=True, exist_ok=True)
                saf_dest = monthly_dir / fname
                rel_p = f"superannuation/2026-2027/{fname}"
            else:
                saf_dest = saf_base / fname
                rel_p = f"superannuation/{fname}"
            saf_dest.write_bytes(contents)
            logger.success(f"[SAF] Saved uploaded Superannuation statement to {saf_dest}")
            try:
                record_uploaded_document(
                    tid,
                    doc_type="SAF_PDF",
                    original_filename=fname,
                    storage_rel_path=rel_p,
                    file_bytes=contents,
                    member_id=member_id,
                )
            except Exception:
                pass
            rt.saf.get_details(force_reload=True)
            portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
            if user:
                portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
            return {
                "status": "success",
                "category": "SAF",
                "filename": fname,
                "message": "Superannuation Statement uploaded and processed successfully",
                "portfolio": portfolio.model_dump(),
            }

        # EPF
        if cat == "EPF" or "EMPLOYEES' PROVIDENT FUND" in first_txt or "PROVIDENT FUND STATEMENT" in first_txt or "UAN" in first_txt:
            epf_base = paths["provident_fund"]
            epf_base.mkdir(parents=True, exist_ok=True)
            if "MONTHLY" in first_txt or any(m in fname.upper() for m in ("APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC", "JAN", "FEB", "MAR")):
                monthly_dir = epf_base / "2026-2027"
                monthly_dir.mkdir(parents=True, exist_ok=True)
                epf_dest = monthly_dir / fname
                rel_p = f"provident_fund/2026-2027/{fname}"
            else:
                epf_dest = epf_base / fname
                rel_p = f"provident_fund/{fname}"
            epf_dest.write_bytes(contents)
            logger.success(f"[EPF] Saved uploaded EPF statement to {epf_dest}")
            try:
                record_uploaded_document(
                    tid,
                    doc_type="EPF_PDF",
                    original_filename=fname,
                    storage_rel_path=rel_p,
                    file_bytes=contents,
                    member_id=member_id,
                )
            except Exception:
                pass
            rt.epf.get_details(force_reload=True)
            portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
            if user:
                portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
            return {
                "status": "success",
                "category": "EPF",
                "filename": fname,
                "message": "EPF Statement uploaded and processed successfully",
                "portfolio": portfolio.model_dump(),
            }

        # Default: CAMS / KFintech CAS PDF
        save_dir = paths["statements"]
        save_dir.mkdir(parents=True, exist_ok=True)
        dest_path = save_dir / fname
        dest_path.write_bytes(contents)

        if password and password.strip():
            clean_pwd = password.strip()
            existing_cams = next(
                (c for c in get_tenant_connections(tid, include_secrets=True) if str(c.get("source", "")).upper() == "CAMS_IMAP"),
                None,
            )
            curr_raw = ((existing_cams or {}).get("credentials") or {}).get("cas_pdf_password", "")
            curr_pwds = [p.strip() for p in str(curr_raw).split(",") if p.strip()]
            if clean_pwd not in curr_pwds:
                curr_pwds.append(clean_pwd)
                new_pwd_str = ",".join(curr_pwds)
                try:
                    creds = dict((existing_cams or {}).get("credentials") or {})
                    creds["cas_pdf_password"] = new_pwd_str
                    upsert_tenant_connection(
                        tid,
                        connection_id=(existing_cams["id"] if existing_cams else None),
                        source="CAMS_IMAP",
                        member_id=member_id,
                        label="CAS PDF Password",
                        credentials=creds,
                    )
                    rt = _get_tenant_entry(tid, reload_runtime=True).runtime
                except Exception as e:
                    logger.warning(f"[CAMS] Could not persist CAS password to tenant connection: {e}")

        try:
            record_uploaded_document(
                tid,
                doc_type="CAMS_CAS_PDF",
                original_filename=fname,
                storage_rel_path=f"statements/{fname}",
                file_bytes=contents,
                member_id=member_id,
            )
        except Exception:
            pass
        logger.info(f"Saved uploaded CAS statement for tenant {tid[:8]}: {dest_path}")
        from modules.xirr import invalidate_cams_cache
        invalidate_cams_cache(tid)
        portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
        if user:
            portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
        return {
            "status": "success",
            "category": "CAS_MF",
            "filename": fname,
            "message": "Mutual Fund eCAS statement uploaded and synchronized successfully",
            "portfolio": portfolio.model_dump(),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error handling universal upload: {e}")
        raise HTTPException(status_code=500, detail=str(e))


class NPSOverrideRequest(BaseModel):
    holding_id: str
    units: float


class NPSResetRequest(BaseModel):
    holding_id: str


@app.post("/api/nps/update-units")
def update_nps_units(req: NPSOverrideRequest, authorization: Optional[str] = Header(None)):
    """Update units for an NPS holding and recalculate portfolio dynamically."""
    if req.units <= 0:
        raise HTTPException(status_code=400, detail="Units must be greater than 0.")
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    rt = _get_tenant_entry(tid).runtime
    success = rt.nps.update_units(req.holding_id, req.units)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to save NPS units override.")
    portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
    if user:
        portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
    return {
        "status": "success",
        "message": f"Successfully updated units for {req.holding_id} to {req.units}",
        "portfolio": portfolio.model_dump(),
    }


@app.post("/api/nps/reset-units")
def reset_nps_units(req: NPSResetRequest, authorization: Optional[str] = Header(None)):
    """Reset NPS units back to the statement baseline."""
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    rt = _get_tenant_entry(tid).runtime
    success = rt.nps.reset_units(req.holding_id)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to reset NPS units.")
    portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
    if user:
        portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
    return {
        "status": "success",
        "message": f"Reset units for {req.holding_id} back to statement baseline",
        "portfolio": portfolio.model_dump(),
    }



from modules.reit_payouts import (
    get_all_reit_payouts,
    update_reit_payout,
    add_reit_payout,
    delete_reit_payout,
    reset_reit_payouts,
    clean_symbol,
)


class REITPayoutUpdateRequest(BaseModel):
    payout_id: str
    amount: float
    units: Optional[float] = None
    is_included: bool = True


class REITPayoutAddRequest(BaseModel):
    symbol: str
    date: str
    amount: float
    units: float
    description: Optional[str] = "Quarterly Distribution"


class REITPayoutDeleteRequest(BaseModel):
    payout_id: str


class REITPayoutResetRequest(BaseModel):
    symbol: Optional[str] = None


@app.get("/api/reit/payouts")
def get_reit_payouts(symbol: Optional[str] = None, authorization: Optional[str] = Header(None)):
    """Retrieve all REIT/InvIT quarterly payouts or for a specific symbol."""
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    all_p = get_all_reit_payouts(tenant_id=tid)
    if symbol:
        sym = clean_symbol(symbol)
        payouts = all_p.get(sym, [])
        return {
            "symbol": sym,
            "payouts": payouts,
            "total_cash": sum(p["amount"] for p in payouts if p.get("is_included", True)),
            "count": len(payouts),
        }
    return {
        "payouts": all_p,
        "grand_total_cash": sum(sum(p["amount"] for p in pl if p.get("is_included", True)) for pl in all_p.values()),
    }


@app.post("/api/reit/payouts/update")
def api_update_reit_payout(req: REITPayoutUpdateRequest, authorization: Optional[str] = Header(None)):
    """Update an existing quarterly payout amount or unit count."""
    if req.amount < 0:
        raise HTTPException(status_code=400, detail="Amount cannot be negative.")
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    success = update_reit_payout(req.payout_id, req.amount, req.units, req.is_included, tenant_id=tid)
    if not success:
        raise HTTPException(status_code=404, detail="Payout entry not found.")
    portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
    if user:
        portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
    return {
        "status": "success",
        "message": f"Updated payout {req.payout_id}",
        "portfolio": portfolio.model_dump(),
    }


@app.post("/api/reit/payouts/add")
def api_add_reit_payout(req: REITPayoutAddRequest, authorization: Optional[str] = Header(None)):
    """Add a new quarterly payout record for a REIT / InvIT."""
    if req.amount < 0 or req.units < 0:
        raise HTTPException(status_code=400, detail="Amount and units must be non-negative.")
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    success = add_reit_payout(req.symbol, req.date, req.amount, req.units, req.description, tenant_id=tid)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to add payout entry.")
    portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
    if user:
        portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
    return {
        "status": "success",
        "message": f"Added payout for {req.symbol} on {req.date}",
        "portfolio": portfolio.model_dump(),
    }


@app.post("/api/reit/payouts/delete")
def api_delete_reit_payout(req: REITPayoutDeleteRequest, authorization: Optional[str] = Header(None)):
    """Delete a quarterly payout record."""
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    success = delete_reit_payout(req.payout_id, tenant_id=tid)
    if not success:
        raise HTTPException(status_code=404, detail="Payout entry not found.")
    portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
    if user:
        portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
    return {
        "status": "success",
        "message": f"Deleted payout {req.payout_id}",
        "portfolio": portfolio.model_dump(),
    }


@app.post("/api/reit/payouts/reset")
def api_reset_reit_payouts(req: REITPayoutResetRequest, authorization: Optional[str] = Header(None)):
    """Reset payouts for a symbol or all REITs to corporate action baseline."""
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    success = reset_reit_payouts(req.symbol, tenant_id=tid)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to reset payouts.")
    portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
    if user:
        portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
    return {
        "status": "success",
        "message": f"Reset payouts for {req.symbol or 'all REITs'}",
        "portfolio": portfolio.model_dump(),
    }





@app.get("/api/calendar")
def get_calendar_endpoint(days_ahead: int = 45, force: bool = False, authorization: Optional[str] = Header(None)):
    """Retrieve consolidated cash flow (dividends, DPU, SGB coupons, SIP debits) and catalysts."""
    try:
        user = _get_request_user(authorization)
        tid = _get_tenant_id(user)
        portfolio = get_or_sync_portfolio(tenant_id=tid)
        if user:
            portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
        from modules.calendar_engine import build_consolidated_calendar
        return build_consolidated_calendar(portfolio, days_ahead=days_ahead, force=force, tenant_id=tid)
    except Exception as e:
        logger.error(f"Error fetching calendar: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/proxy/pdf")
def proxy_pdf_endpoint(url: str):
    """
    Proxies and streams remote PDF documents (from BSE, NSE, corporate portals)
    to enable safe, cross-origin inline viewing in an embedded iframe without
    X-Frame-Options blocking. Uses local disk caching for instant subsequent loads.
    """
    import hashlib
    from pathlib import Path
    from curl_cffi import requests as cffi_requests
    
    if not url or not (url.startswith("http://") or url.startswith("https://")):
        raise HTTPException(status_code=400, detail="Invalid URL protocol")
    
    cache_dir = Path("data/pdf_cache")
    cache_dir.mkdir(parents=True, exist_ok=True)
    
    url_hash = hashlib.sha256(url.encode("utf-8")).hexdigest()
    cached_file = cache_dir / f"{url_hash}.pdf"
    
    if cached_file.exists() and cached_file.stat().st_size > 0:
        return FileResponse(
            path=str(cached_file),
            media_type="application/pdf",
            headers={
                "Content-Disposition": "inline",
                "Cache-Control": "public, max-age=86400",
            }
        )
        
    try:
        r = cffi_requests.get(url, impersonate="chrome120", allow_redirects=True, timeout=25)
        if r.status_code != 200:
            raise HTTPException(status_code=r.status_code, detail=f"Upstream returned HTTP {r.status_code}")
            
        content = r.content
        if not content:
            raise HTTPException(status_code=502, detail="Empty response received from document server")
            
        with open(cached_file, "wb") as f:
            f.write(content)
            
        return Response(
            content=content,
            media_type="application/pdf",
            headers={
                "Content-Disposition": "inline",
                "Cache-Control": "public, max-age=86400",
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching PDF for proxy from {url}: {e}")
        raise HTTPException(status_code=502, detail=f"Failed to fetch upstream PDF: {e}")


@app.get("/api/results/tracker")
def get_quarterly_results_endpoint(force: bool = False, authorization: Optional[str] = Header(None)):
    """Retrieve normalized multi-quarter earnings & financial performances for portfolio Indian stocks, REITs, and InvITs."""
    try:
        user = _get_request_user(authorization)
        tid = _get_tenant_id(user)
        portfolio = get_or_sync_portfolio(tenant_id=tid)
        if user:
            portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
        from modules.quarterly_results_engine import build_quarterly_results_report
        return build_quarterly_results_report(portfolio.holdings, force=force)
    except Exception as e:
        logger.error(f"Error generating quarterly results report: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/lookthrough")
def get_lookthrough_endpoint(force: bool = False, authorization: Optional[str] = Header(None)):
    """Retrieve consolidated corporate look-through exposures across direct equities, MFs, and ETFs."""
    try:
        user = _get_request_user(authorization)
        tid = _get_tenant_id(user)
        portfolio = get_or_sync_portfolio(tenant_id=tid)
        if user:
            portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
        from modules.lookthrough_engine import build_consolidated_look_through
        return build_consolidated_look_through(portfolio, force=force)
    except Exception as e:
        logger.error(f"Error fetching lookthrough: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/mf-overlap")
def get_mf_overlap_endpoint(force: bool = False, authorization: Optional[str] = Header(None)):
    """Retrieve pairwise portfolio overlap % and common stocks across mutual funds."""
    try:
        user = _get_request_user(authorization)
        tid = _get_tenant_id(user)
        portfolio = get_or_sync_portfolio(tenant_id=tid)
        if user:
            portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
        from modules.mf_analytics import build_portfolio_overlap_matrix
        return build_portfolio_overlap_matrix(portfolio, force=force)
    except Exception as e:
        logger.error(f"Error fetching mutual fund overlap: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/insurance/details")
def get_insurance_details_api(authorization: Optional[str] = Header(None)):
    """Retrieve dynamic life insurance configuration and accrual."""
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    _ensure_source_access(user, tid, "INSURANCE")
    details = _get_tenant_entry(tid).runtime.insurance.get_details(force_reload=True)
    if not details:
        raise HTTPException(status_code=404, detail="No Insurance configuration found.")
    return details


@app.post("/api/insurance/update")
def update_insurance_api(req: Dict[str, Any], authorization: Optional[str] = Header(None)):
    """Update insurance valuation, rate, and metadata."""
    user, tid = _require_full_household_access(authorization)
    rt = _get_tenant_entry(tid).runtime
    new_amt = float(req.get("amount", 1088564.0))
    rate = float(req.get("annual_rate", 6.0))
    inv = float(req.get("invested_amount", new_amt)) if req.get("invested_amount") is not None else None
    prov = req.get("provider")
    name = req.get("name")
    notes = req.get("notes")
    updated = rt.insurance.update_config(new_amt, rate, invested_amount=inv, provider=prov, name=name, notes=notes)
    record_manual_audit_safe(
        source="INSURANCE",
        current_value_inr=float(updated.get("computed_current_value", new_amt)),
        invested_inr=float(updated.get("computed_invested_value", inv if inv is not None else new_amt)),
        annual_rate=rate,
        notes=notes,
        tenant_id=tid,
    )
    portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
    if user:
        portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
    return {"status": "success", "insurance": updated, "portfolio": portfolio.model_dump()}


@app.get("/api/cash/details")
def get_cash_details_api(authorization: Optional[str] = Header(None)):
    """Retrieve dynamic cash & savings configuration and accrual."""
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    _ensure_source_access(user, tid, "CASH")
    details = _get_tenant_entry(tid).runtime.cash.get_details(force_reload=True)
    if not details:
        raise HTTPException(status_code=404, detail="No Cash configuration found.")
    return details


@app.post("/api/cash/update")
def update_cash_api(req: Dict[str, Any], authorization: Optional[str] = Header(None)):
    """Update cash balance, interest rate, and metadata."""
    user, tid = _require_full_household_access(authorization)
    rt = _get_tenant_entry(tid).runtime
    new_amt = float(req.get("amount", 1200000.0))
    rate = float(req.get("annual_rate", 2.5))
    inv = float(req.get("invested_amount", new_amt)) if req.get("invested_amount") is not None else None
    acct = req.get("account_type")
    name = req.get("name")
    notes = req.get("notes")
    updated = rt.cash.update_config(new_amt, rate, invested_amount=inv, account_type=acct, name=name, notes=notes)
    record_manual_audit_safe(
        source="CASH",
        current_value_inr=float(updated.get("computed_current_value", new_amt)),
        invested_inr=float(updated.get("computed_invested_value", inv if inv is not None else new_amt)),
        annual_rate=rate,
        notes=notes,
        tenant_id=tid,
    )
    portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
    if user:
        portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
    return {"status": "success", "cash": updated, "portfolio": portfolio.model_dump()}


@app.get("/api/gratuity/details")
def get_gratuity_details_api(authorization: Optional[str] = Header(None)):
    """Retrieve statutory gratuity details and formula."""
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    _ensure_source_access(user, tid, "GRATUITY")
    details = _get_tenant_entry(tid).runtime.gratuity.get_details()
    if not details:
        raise HTTPException(status_code=404, detail="No Gratuity configuration found.")
    return details


@app.post("/api/gratuity/update")
def update_gratuity_api(req: Dict[str, Any], authorization: Optional[str] = Header(None)):
    """Update gratuity entitlement valuation."""
    user, tid = _require_full_household_access(authorization)
    rt = _get_tenant_entry(tid).runtime
    new_val = float(req.get("amount", 2000000.0))
    if new_val < 0:
        raise HTTPException(status_code=400, detail="Gratuity amount must be positive.")
    updated = rt.gratuity.update_amount(new_val)
    record_manual_audit_safe(
        source="GRATUITY",
        current_value_inr=float(updated.get("current_value", new_val)),
        invested_inr=float(updated.get("invested_value", new_val)),
        notes=updated.get("notes"),
        tenant_id=tid,
    )
    portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
    if user:
        portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
    return {"status": "success", "gratuity": updated, "portfolio": portfolio.model_dump()}

@app.get("/api/ppf/details")
def get_ppf_details_api(account: Optional[str] = None, authorization: Optional[str] = Header(None)):
    """Retrieve detailed 20-year annual and passbook breakdown of PPF corpus."""
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    _ensure_source_access(user, tid, "PPF")
    details = _get_tenant_entry(tid).runtime.ppf.get_details(identifier=account, force_reload=True)
    if not details:
        raise HTTPException(status_code=404, detail="No PPF statement data found.")
    return details

@app.get("/api/superannuation/details")
def get_superannuation_details_api(authorization: Optional[str] = Header(None)):
    """Retrieve detailed 24-year annual and monthly breakdown of Superannuation corpus."""
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    _ensure_source_access(user, tid, "SUPERANNUATION")
    details = _get_tenant_entry(tid).runtime.saf.get_details()
    if not details:
        raise HTTPException(status_code=404, detail="No Superannuation statement data found.")
    return details

@app.get("/api/epf/details")
def get_epf_details_api(authorization: Optional[str] = Header(None)):
    """Retrieve detailed 24-year annual and monthly breakdown of EPF corpus."""
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    _ensure_source_access(user, tid, "EPF")
    details = _get_tenant_entry(tid).runtime.epf.get_details()
    if not details:
        raise HTTPException(status_code=404, detail="No EPF statement data found.")
    return details


@app.get("/api/indmoney/details")
def get_indmoney_details_api(authorization: Optional[str] = Header(None)):
    """Retrieve summary metadata, wallet cash, and portfolio details for INDmoney."""
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    _ensure_source_access(user, tid, "INDMONEY")
    details = _get_tenant_entry(tid).runtime.indmoney.get_details()
    if not details:
        raise HTTPException(status_code=404, detail="No INDmoney data found.")
    return details


@app.post("/api/indmoney/update-summary")
def update_indmoney_summary_api(payload: Dict[str, Any], authorization: Optional[str] = Header(None)):
    """Update INDmoney summary JSON and trigger portfolio resync."""
    try:
        user, tid = _require_full_household_access(authorization)
        rt = _get_tenant_entry(tid).runtime
        res = rt.indmoney.update_summary_json(payload)
        get_or_sync_portfolio(tenant_id=tid, force=True)
        return {"status": "success", "details": res}
    except Exception as e:
        logger.error(f"Error updating INDmoney summary: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/indmoney/upload")
async def upload_indmoney_file(file: UploadFile = File(...), authorization: Optional[str] = Header(None)):
    """Upload an INDmoney summary JSON or order book Excel (.xls / .xlsx) and refresh."""
    try:
        user, tid = _require_full_household_access(authorization)
        rt = _get_tenant_entry(tid).runtime
        paths = resolve_tenant_storage_paths(tid)
        save_dir = paths["indmoney"]
        save_dir.mkdir(parents=True, exist_ok=True)
        filename = os.path.basename(file.filename or "indmoney_upload")
        contents = await file.read()

        if filename.lower().endswith(".json"):
            data = json.loads(contents.decode("utf-8"))
            rt.indmoney.update_summary_json(data)
        elif filename.lower().endswith((".xls", ".xlsx")):
            dest = save_dir / filename
            dest.write_bytes(contents)
            rt.indmoney.get_order_book_trades(force_reload=True)
        else:
            raise HTTPException(status_code=400, detail="Only .json, .xls, and .xlsx files are supported.")

        try:
            record_uploaded_document(
                tid,
                doc_type="INDMONEY",
                original_filename=filename,
                storage_rel_path=f"indmoney/{filename}",
                file_bytes=contents,
            )
        except Exception:
            pass
        portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
        if user:
            portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
        details = rt.indmoney.get_details(force_reload=True)
        return {
            "status": "success",
            "message": f"Successfully uploaded {filename} and refreshed INDmoney portfolio!",
            "details": details,
            "portfolio": portfolio.model_dump(),
        }
    except Exception as e:
        logger.error(f"Error uploading INDmoney file: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/paasa/details")
def get_paasa_details_api(force: bool = False, authorization: Optional[str] = Header(None)):
    """Retrieve summary metadata, cash, and portfolio details for Paasa (IBKR)."""
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    _ensure_source_access(user, tid, "PAASA")
    details = _get_tenant_entry(tid).runtime.paasa.get_details(force_reload=force)
    if not details:
        raise HTTPException(status_code=404, detail="No Paasa/IBKR data found.")
    return details


@app.post("/api/paasa/sync")
def sync_paasa_endpoint(force: bool = True, authorization: Optional[str] = Header(None)):
    """Explicitly trigger live sync for Paasa (IBKR Flex) and refresh quotes and portfolio cache."""
    try:
        user, tid = _require_full_household_access(authorization)
        rt = _get_tenant_entry(tid).runtime
        rt.paasa.sync_flex_statement(force=force)
        details = rt.paasa.get_details(force_reload=True)
        portfolio = get_or_sync_portfolio(tenant_id=tid, force=True)
        if user:
            portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
        return {
            "status": "success",
            "message": "Paasa (IBKR) holdings and live quotes refreshed.",
            "details": details,
            "sync_status": rt.paasa.last_sync_status,
            "sync_message": rt.paasa.last_sync_message,
            "portfolio": portfolio.model_dump() if portfolio else None,
        }
    except Exception as e:
        logger.error(f"Error syncing Paasa / IBKR: {e}")
        raise HTTPException(status_code=500, detail=str(e))



@app.get("/api/copilot/models")
def get_copilot_models(authorization: Optional[str] = Header(None)):
    """Retrieve available AI models and active BYOK provider for the caller's tenant."""
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    copilot = CopilotFactory.for_tenant(tid)
    return {
        "models": copilot.get_available_models(),
        "active_provider": copilot.active_provider,
        "is_configured": copilot.is_configured,
        "tenant_id": tid,
    }


@app.post("/api/copilot/chat", response_model=ChatResponse)
def copilot_chat(req: ChatRequest, authorization: Optional[str] = Header(None)):
    """Ask natural language questions to the BYOK AI Copilot grounded in tenant portfolio holdings (RBAC-scoped)."""
    try:
        user = _get_request_user(authorization)
        tid = _get_tenant_id(user)
        portfolio = get_or_sync_portfolio(tenant_id=tid)
        if user:
            portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
        copilot = CopilotFactory.for_tenant(tid)
        result = copilot.analyze_portfolio(portfolio, prompt=req.prompt, model_id=req.model)
        if isinstance(result, dict):
            return ChatResponse(
                reply=result.get("reply", ""),
                model=result.get("model"),
                provider=result.get("provider")
            )
        return ChatResponse(reply=str(result))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Copilot error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/copilot/analyze-fund")
def copilot_analyze_fund(req: FundAnalysisRequest, authorization: Optional[str] = Header(None)):
    """Institutional-grade AI due diligence and buy/hold/sell advisory for an individual mutual fund / ETF."""
    try:
        user = _get_request_user(authorization)
        tid = _get_tenant_id(user)
        portfolio = get_or_sync_portfolio(tenant_id=tid)
        if user:
            portfolio = filter_portfolio_for_user(portfolio, user.get("allowed_owners", ["*"]))
        copilot = CopilotFactory.for_tenant(tid)
        result = copilot.analyze_fund(
            portfolio,
            fund_name=req.fund_name,
            isin=req.isin,
            model_id=req.model
        )
        return result
    except Exception as e:
        logger.error(f"Fund analysis error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# Historical Net Worth & Benchmark Comparison Endpoints (RBAC-Enforced)
# ============================================================================


@app.get("/api/history/performance")
def get_history_performance_api(
    range: str = Query("1Y"),
    owner: str = Query("ALL"),
    scope: str = Query("ALL"),
    benchmarks: str = Query("NIFTY50,SP500_INR,GOLD,BLENDED"),
    blend: Optional[str] = Query(None),
    granularity: str = Query("auto"),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    force_refresh_benchmarks: bool = Query(False),
    auto_backfill: bool = Query(True),
    authorization: Optional[str] = Header(None),
):
    """
    Retrieve historical Net Worth time series, Time-Weighted Return (Base 100),
    Public Market Equivalent (What-If SIP), drawdown/risk analytics, and Monthly/FY heatmap.
    Strictly enforces JWT allowed_owners RBAC.
    """
    try:
        user = _get_request_user(authorization)
        tid = _get_tenant_id(user)
        allowed_owners = user.get("allowed_owners", ["*"]) if user else ["*"]
        bm_list = [b.strip() for b in benchmarks.split(",") if b.strip()]

        from modules.benchmark_engine import get_performance_report
        from modules.history_reconstructor import run_full_backfill
        from modules.history_store import get_history_store

        store = get_history_store(tenant_id=tid)
        tenant_owners = get_tenant_member_names(tid) or None
        return get_performance_report(
            range_key=range,
            requested_owner=owner,
            user_allowed_owners=allowed_owners,
            scope=scope,
            benchmarks=bm_list,
            blend_str=blend,
            granularity=granularity,
            start_date=start_date,
            end_date=end_date,
            force_refresh_benchmarks=force_refresh_benchmarks,
            auto_backfill=auto_backfill,
            store=store,
            backfill_runner=lambda: run_full_backfill(store=store, portfolio=get_or_sync_portfolio(tenant_id=tid)),
            tenant_owners=tenant_owners,
        )
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[History API] Error computing performance analytics: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/history/snapshot")
def capture_history_snapshot_api(authorization: Optional[str] = Header(None)):
    """Force a portfolio sync and persist/update today's IST LIVE_SNAPSHOT (super-admin only)."""
    try:
        user = _get_request_user(authorization)
        if user and "*" not in user.get("allowed_owners", ["*"]):
            raise HTTPException(status_code=403, detail="Super-admin access required to capture global snapshots.")

        tid = _get_tenant_id(user)
        portfolio = get_or_sync_portfolio(tenant_id=tid, force=True, snapshot_note="manual_api_snapshot")
        from modules.history_store import get_history_store
        return {
            "status": "success",
            "total_current_value_inr": portfolio.total_current_value_inr,
            "holdings_count": len(portfolio.holdings),
            "coverage": get_history_store(tenant_id=tid).get_coverage_stats(),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[History API] Snapshot capture error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/history/backfill")
def trigger_history_backfill_api(
    start_date: Optional[str] = Query(None),
    force_refresh_prices: bool = Query(False),
    authorization: Optional[str] = Header(None),
):
    """Rebuild historical daily portfolio curve across Part A & Part B sources (super-admin only)."""
    try:
        user = _get_request_user(authorization)
        if user and "*" not in user.get("allowed_owners", ["*"]):
            raise HTTPException(status_code=403, detail="Super-admin access required to run historical backfill.")

        tid = _get_tenant_id(user)
        from modules.history_reconstructor import DEFAULT_PART_A_START, run_full_backfill
        from modules.history_store import get_history_store
        s_dt = datetime.strptime(start_date[:10], "%Y-%m-%d").date() if start_date else DEFAULT_PART_A_START
        portfolio = get_or_sync_portfolio(tenant_id=tid)
        return run_full_backfill(
            store=get_history_store(tenant_id=tid),
            portfolio=portfolio,
            start_date=s_dt,
            force_refresh_prices=force_refresh_prices,
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=f"Invalid start_date: {ve}")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[History API] Backfill error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


class TargetProfileRequest(BaseModel):
    owner: str = "ALL"
    scope_mode: str = "LIQUID_DEPLOYABLE"
    targets: Dict[str, float]
    tolerance_band_pct: float = 3.0
    constraints: Dict[str, Any] = {}


class RebalanceRequest(BaseModel):
    owner: str = "ALL"
    scope_mode: str = "LIQUID_DEPLOYABLE"
    targets: Optional[Dict[str, float]] = None
    tolerance_band_pct: float = 3.0
    fresh_cash_inr: float = 0.0
    allow_stcg: bool = False
    min_domestic_trade_inr: float = 10000.0
    min_overseas_trade_inr: float = 45000.0
    benchmark_blend: Optional[Dict[str, float]] = None
    cash_target_pct: float = 2.0


class FireScenarioRequest(BaseModel):
    owner: str = "ALL"
    scenario_id: Optional[str] = None
    name: str = "Default FIRE Plan"
    config: Dict[str, Any] = {}
    milestones: List[Dict[str, Any]] = []


class FireSimulateRequest(BaseModel):
    owner: str = "ALL"
    config: Optional[Dict[str, Any]] = None
    milestones: Optional[List[Dict[str, Any]]] = None
    include_stress_tests: bool = True
    include_withdrawal_schedule: bool = True


def _resolve_planner_scope(requested_owner: str, authorization: Optional[str]) -> Dict[str, Any]:
    """Enforce JWT + tenant_id + allowed_owners RBAC for Rebalance & FIRE planner routes."""
    from modules.benchmark_engine import resolve_allowed_owners
    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    allowed = user.get("allowed_owners", ["*"]) if user else ["*"]
    tenant_owners = get_tenant_member_names(tid) or None
    eff, opts = resolve_allowed_owners(requested_owner, allowed, tenant_owners=tenant_owners)
    profile_owner = "ALL" if (eff is None or (len(eff) > 1 and requested_owner.upper() == "ALL")) else eff[0]
    portfolio = get_or_sync_portfolio(tenant_id=tid)
    if user:
        portfolio = filter_portfolio_for_user(portfolio, allowed)
    return {
        "tenant_id": tid,
        "effective_owners": eff,
        "available_owners": opts,
        "profile_owner": profile_owner,
        "portfolio": portfolio,
    }


@app.get("/api/planner/targets")
def get_planner_targets_api(
    owner: str = Query("ALL"),
    scope_mode: str = Query("LIQUID_DEPLOYABLE"),
    authorization: Optional[str] = Header(None),
):
    """Return saved target allocation profile (or defaults), presets, and live drift breakdown."""
    try:
        ctx = _resolve_planner_scope(owner, authorization)
        from modules.history_store import get_history_store
        from modules.rebalance_engine import (
            ALLOCATION_CATEGORY_META,
            POLICY_PRESETS,
            build_default_target_weights,
            compute_allocation_drift,
        )

        store = get_history_store(tenant_id=ctx["tenant_id"])
        saved = store.get_target_profile(owner_scope=ctx["profile_owner"], scope_mode=scope_mode)
        targets = saved["targets"] if saved else build_default_target_weights(scope_mode)
        band = saved["tolerance_band_pct"] if saved else 3.0
        constraints = saved["constraints"] if saved else {}

        drift = compute_allocation_drift(
            ctx["portfolio"].holdings,
            targets=targets,
            scope_mode=scope_mode,
            tolerance_band_pct=band,
            owner_filter=ctx["profile_owner"],
        )
        return {
            "owner_scope": ctx["profile_owner"],
            "available_owners": ctx["available_owners"],
            "scope_mode": drift["scope_mode"],
            "is_saved": bool(saved),
            "updated_at": saved["updated_at"] if saved else None,
            "targets": drift["targets_normalized"],
            "tolerance_band_pct": band,
            "constraints": constraints,
            "presets": list(POLICY_PRESETS.values()),
            "categories_meta": list(ALLOCATION_CATEGORY_META.values()),
            "drift_report": drift,
        }
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Planner API] Error fetching target policy: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.put("/api/planner/targets")
def save_planner_targets_api(
    req: TargetProfileRequest,
    authorization: Optional[str] = Header(None),
):
    """Persist normalized 8-category allocation targets & constraints for the authorized owner scope."""
    try:
        ctx = _resolve_planner_scope(req.owner, authorization)
        from modules.history_store import get_history_store
        from modules.rebalance_engine import normalize_targets_pct

        clean_targets = normalize_targets_pct(req.targets)
        saved = get_history_store(tenant_id=ctx["tenant_id"]).upsert_target_profile(
            owner_scope=ctx["profile_owner"],
            scope_mode=req.scope_mode,
            targets=clean_targets,
            tolerance_band_pct=req.tolerance_band_pct,
            constraints=req.constraints,
        )
        return {"status": "success", **saved}
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Planner API] Error saving target policy: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/planner/rebalance")
def run_tax_aware_rebalance_api(
    req: RebalanceRequest,
    authorization: Optional[str] = Header(None),
):
    """Run drift diagnostics, zero-tax cash/SIP/NPS cures, and per-PAN FIFO tax-aware rebalance."""
    try:
        ctx = _resolve_planner_scope(req.owner, authorization)
        from modules.history_store import get_history_store
        from modules.rebalance_engine import (
            plan_tax_aware_rebalance,
            targets_from_benchmark_blend,
        )

        effective_targets = req.targets
        if not effective_targets and req.benchmark_blend:
            effective_targets = targets_from_benchmark_blend(req.benchmark_blend, cash_target_pct=req.cash_target_pct)
        elif not effective_targets:
            saved = get_history_store(tenant_id=ctx["tenant_id"]).get_target_profile(owner_scope=ctx["profile_owner"], scope_mode=req.scope_mode)
            if saved:
                effective_targets = saved["targets"]

        from modules.calendar_engine import get_active_sip_mandates
        from modules.tax_planner import compute_tax_harvesting_plan
        member_aliases = {m["display_name"]: m.get("match_aliases", []) for m in get_tenant_members(ctx["tenant_id"])}
        tenant_tax_plan = compute_tax_harvesting_plan(
            ctx["portfolio"],
            owner_filter=ctx["profile_owner"],
            tenant_id=ctx["tenant_id"],
            member_aliases=member_aliases or None,
        )
        tenant_mandates = get_active_sip_mandates(tenant_id=ctx["tenant_id"])
        plan = plan_tax_aware_rebalance(
            portfolio=ctx["portfolio"],
            targets=effective_targets,
            scope_mode=req.scope_mode,
            tolerance_band_pct=req.tolerance_band_pct,
            owner_filter=ctx["profile_owner"],
            fresh_cash_inr=req.fresh_cash_inr,
            allow_stcg=req.allow_stcg,
            min_domestic_trade_inr=req.min_domestic_trade_inr,
            min_overseas_trade_inr=req.min_overseas_trade_inr,
            tax_plan=tenant_tax_plan,
            mandates=tenant_mandates,
        )
        plan["available_owners"] = ctx["available_owners"]
        return plan
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Planner API] Error running tax-aware rebalance: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/planner/fire-config")
def get_fire_config_api(
    owner: str = Query("ALL"),
    authorization: Optional[str] = Header(None),
):
    """Return saved FIRE scenarios alongside live portfolio liquidity & passive cashflow defaults."""
    try:
        ctx = _resolve_planner_scope(owner, authorization)
        from modules.fire_engine import DEFAULT_FIRE_CONFIG, build_fire_baseline_from_portfolio
        from modules.history_store import get_history_store

        baseline = build_fire_baseline_from_portfolio(
            ctx["portfolio"],
            owner_filter=ctx["profile_owner"],
            tenant_id=ctx["tenant_id"],
        )
        saved_list = get_history_store(tenant_id=ctx["tenant_id"]).list_fire_scenarios(owner_scope=ctx["profile_owner"])
        defaults = {
            **DEFAULT_FIRE_CONFIG,
            "monthly_sip_inr": baseline["observed_monthly_sip_inr"],
            "passive_income_annual_inr": baseline["observed_annual_passive_income_inr"],
        }
        return {
            "owner_scope": ctx["profile_owner"],
            "available_owners": ctx["available_owners"],
            "baseline": baseline,
            "defaults": defaults,
            "saved_scenarios": saved_list,
        }
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Planner API] Error fetching FIRE config: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.put("/api/planner/fire-config")
def save_fire_config_api(
    req: FireScenarioRequest,
    authorization: Optional[str] = Header(None),
):
    """Save or update a household/member FIRE scenario and lump-sum milestones."""
    try:
        ctx = _resolve_planner_scope(req.owner, authorization)
        from modules.history_store import get_history_store

        saved = get_history_store(tenant_id=ctx["tenant_id"]).upsert_fire_scenario(
            owner_scope=ctx["profile_owner"],
            name=req.name,
            config=req.config,
            milestones=req.milestones,
            scenario_id=req.scenario_id,
        )
        return {"status": "success", **saved}
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Planner API] Error saving FIRE scenario: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/planner/fire-simulate")
def simulate_fire_api(
    req: FireSimulateRequest,
    authorization: Optional[str] = Header(None),
):
    """Run deterministic bridge, 3-bucket withdrawal model, Monte Carlo fan, and stress scenarios."""
    try:
        ctx = _resolve_planner_scope(req.owner, authorization)
        from modules.fire_engine import simulate_fire_plan
        from modules.history_store import get_history_store

        cfg = req.config
        milestones = req.milestones
        if cfg is None or milestones is None:
            saved_list = get_history_store(tenant_id=ctx["tenant_id"]).list_fire_scenarios(owner_scope=ctx["profile_owner"])
            if saved_list:
                if cfg is None:
                    cfg = saved_list[0].get("config")
                if milestones is None:
                    milestones = saved_list[0].get("milestones")

        res = simulate_fire_plan(
            portfolio=ctx["portfolio"],
            config=cfg,
            milestones=milestones,
            owner_filter=ctx["profile_owner"],
            include_stress_tests=req.include_stress_tests,
            include_withdrawal_schedule=req.include_withdrawal_schedule,
            tenant_id=ctx["tenant_id"],
        )
        res["available_owners"] = ctx["available_owners"]
        return res
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Planner API] Error simulating FIRE plan: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# Tenant Management & BYOK Configuration Endpoints
# ============================================================================


class TenantMemberRequest(BaseModel):
    display_name: str
    relationship_tag: str = "family"
    avatar_icon: str = "user"
    match_aliases: Optional[List[str]] = None
    is_default: bool = False
    sort_order: int = 0


class TenantConnectionRequest(BaseModel):
    connection_id: Optional[str] = None
    source: str
    member_id: Optional[str] = None
    label: str = ""
    credentials: Dict[str, Any] = {}
    is_enabled: bool = True


class TenantAiConfigRequest(BaseModel):
    preferred_provider: Optional[str] = None
    gemini_model: Optional[str] = None
    groq_model: Optional[str] = None
    gemini_api_key: Optional[str] = None
    groq_api_key: Optional[str] = None


def _require_tenant_admin(authorization: Optional[str] = None) -> Tuple[Dict[str, Any], str]:
    user = _require_authenticated_user(authorization)
    if not user.get("is_platform_admin") and user.get("role") not in ("tenant_admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Tenant admin access required.")
    return user, _get_tenant_id(user)


@app.get("/api/tenant/context")
def get_tenant_context_api(authorization: Optional[str] = Header(None)):
    """Return current household context: summary, portfolio members, masked broker connections, and AI status."""
    user = _require_authenticated_user(authorization)
    tid = _get_tenant_id(user)
    all_members = get_tenant_members(tid)
    summary = get_tenant_summary(tid)
    ai_cfg = get_tenant_ai_config(tid, include_secrets=False)
    if _is_scoped_user(user):
        allowed_set = {o.lower().strip() for o in (user.get("allowed_owners") or [])}
        filtered_members = [m for m in all_members if (m.get("display_name") or "").lower().strip() in allowed_set]
        if summary and isinstance(summary.get("members"), list):
            summary = {
                **summary,
                "members": [m for m in summary["members"] if (m.get("display_name") or "").lower().strip() in allowed_set],
            }
        return {
            "tenant": summary,
            "members": filtered_members,
            "connections": [],
            "ai_config": {
                "preferred_provider": ai_cfg.get("preferred_provider", "auto"),
                "gemini_model": ai_cfg.get("gemini_model"),
                "groq_model": ai_cfg.get("groq_model"),
                "has_gemini_key": bool(ai_cfg.get("has_gemini_key")),
                "has_groq_key": bool(ai_cfg.get("has_groq_key")),
            },
        }
    return {
        "tenant": summary,
        "members": all_members,
        "connections": get_tenant_connections(tid, include_secrets=False),
        "ai_config": ai_cfg,
    }


@app.get("/api/tenant/members")
def list_tenant_members_api(authorization: Optional[str] = Header(None)):
    user = _require_authenticated_user(authorization)
    tid = _get_tenant_id(user)
    all_members = get_tenant_members(tid)
    if _is_scoped_user(user):
        allowed_set = {o.lower().strip() for o in (user.get("allowed_owners") or [])}
        return {"members": [m for m in all_members if (m.get("display_name") or "").lower().strip() in allowed_set]}
    return {"members": all_members}


@app.post("/api/tenant/members")
def create_tenant_member_api(req: TenantMemberRequest, authorization: Optional[str] = Header(None)):
    _, tid = _require_tenant_admin(authorization)
    try:
        member = upsert_tenant_member(
            tid,
            display_name=req.display_name,
            relationship_tag=req.relationship_tag,
            avatar_icon=req.avatar_icon,
            match_aliases=req.match_aliases,
            is_default=req.is_default,
            sort_order=req.sort_order,
        )
        invalidate_tenant_cache(tid, reload_runtime=True)
        return {"status": "success", "member": member}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@app.put("/api/tenant/members/{member_id}")
def update_tenant_member_api(
    member_id: str,
    req: TenantMemberRequest,
    authorization: Optional[str] = Header(None),
):
    _, tid = _require_tenant_admin(authorization)
    try:
        member = upsert_tenant_member(
            tid,
            member_id=member_id,
            display_name=req.display_name,
            relationship_tag=req.relationship_tag,
            avatar_icon=req.avatar_icon,
            match_aliases=req.match_aliases,
            is_default=req.is_default,
            sort_order=req.sort_order,
        )
        invalidate_tenant_cache(tid, reload_runtime=True)
        return {"status": "success", "member": member}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@app.delete("/api/tenant/members/{member_id}")
def delete_tenant_member_api(member_id: str, authorization: Optional[str] = Header(None)):
    _, tid = _require_tenant_admin(authorization)
    deleted = delete_tenant_member(tid, member_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Portfolio member not found.")
    invalidate_tenant_cache(tid, reload_runtime=True)
    return {"status": "success", "deleted": member_id}


@app.get("/api/tenant/connections")
def list_tenant_connections_api(authorization: Optional[str] = Header(None)):
    _, tid = _require_tenant_admin(authorization)
    return {"connections": get_tenant_connections(tid, include_secrets=False)}


@app.post("/api/tenant/connections")
def upsert_tenant_connection_api(req: TenantConnectionRequest, authorization: Optional[str] = Header(None)):
    _, tid = _require_tenant_admin(authorization)
    try:
        conn = upsert_tenant_connection(
            tid,
            connection_id=req.connection_id,
            source=req.source,
            member_id=req.member_id,
            label=req.label,
            credentials=req.credentials,
            is_enabled=req.is_enabled,
        )
        invalidate_tenant_cache(tid, reload_runtime=True)
        return {"status": "success", "connection": conn}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@app.delete("/api/tenant/connections/{connection_id}")
def delete_tenant_connection_api(connection_id: str, authorization: Optional[str] = Header(None)):
    _, tid = _require_tenant_admin(authorization)
    deleted = delete_tenant_connection(tid, connection_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Broker connection not found.")
    invalidate_tenant_cache(tid, reload_runtime=True)
    return {"status": "success", "deleted": connection_id}


@app.get("/api/tenant/ai-config")
def get_tenant_ai_config_api(authorization: Optional[str] = Header(None)):
    _, tid = _require_tenant_admin(authorization)
    return {"ai_config": get_tenant_ai_config(tid, include_secrets=False)}


@app.put("/api/tenant/ai-config")
def update_tenant_ai_config_api(req: TenantAiConfigRequest, authorization: Optional[str] = Header(None)):
    _, tid = _require_tenant_admin(authorization)
    updated = upsert_tenant_ai_config(
        tid,
        preferred_provider=req.preferred_provider,
        gemini_model=req.gemini_model,
        groq_model=req.groq_model,
        gemini_api_key=req.gemini_api_key,
        groq_api_key=req.groq_api_key,
    )
    CopilotFactory.invalidate(tid)
    return {"status": "success", "ai_config": updated}


# Mount React production build if available
frontend_dist = os.path.join(os.path.dirname(__file__), "frontend", "dist")
if os.path.exists(frontend_dist):
    assets_dir = os.path.join(frontend_dist, "assets")
    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    def serve_frontend(full_path: str):
        target = os.path.join(frontend_dist, full_path)
        if full_path and os.path.exists(target) and os.path.isfile(target):
            return FileResponse(target)
        return FileResponse(
            os.path.join(frontend_dist, "index.html"),
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api:app", host="0.0.0.0", port=8000, reload=True)



@app.post("/api/copilot/analyze-document")
def copilot_analyze_document(req: DocumentAnalysisRequest, authorization: Optional[str] = Header(None)):
    """
    Downloads/loads cached PDF, passes to BYOK Gemini (native multimodal) or Groq (LPU text),
    and returns structured financial analysis & DPU evaluation with per-tenant disk caching.
    """
    import hashlib
    from pathlib import Path
    from curl_cffi import requests as cffi_requests

    if not req.url or not (req.url.startswith("http://") or req.url.startswith("https://")):
        raise HTTPException(status_code=400, detail="Invalid URL protocol")

    user = _get_request_user(authorization)
    tid = _get_tenant_id(user)
    paths = resolve_tenant_storage_paths(tid)

    # 1. Ensure PDF is downloaded in per-tenant pdf_cache
    pdf_cache_dir = paths["cache"] / "pdf_cache"
    pdf_cache_dir.mkdir(parents=True, exist_ok=True)
    url_hash = hashlib.sha256(req.url.encode("utf-8")).hexdigest()
    pdf_path = pdf_cache_dir / f"{url_hash}.pdf"

    if not pdf_path.exists() or pdf_path.stat().st_size == 0:
        try:
            r = cffi_requests.get(req.url, impersonate="chrome120", allow_redirects=True, timeout=30)
            if r.status_code != 200 or not r.content:
                raise HTTPException(status_code=502, detail=f"Failed to fetch document PDF (HTTP {r.status_code})")
            with open(pdf_path, "wb") as f:
                f.write(r.content)
        except Exception as e:
            logger.error(f"Error fetching PDF for analysis: {e}")
            raise HTTPException(status_code=502, detail=f"Could not retrieve PDF: {e}")

    # 2. Check analysis disk cache if not custom question
    chosen_model = (req.model or "gemini-3.5-flash").lower()
    analysis_cache_dir = paths["ai_doc_analysis"]
    analysis_cache_dir.mkdir(parents=True, exist_ok=True)

    cache_key = f"{url_hash}_{chosen_model}"
    if req.custom_question:
        q_hash = hashlib.md5(req.custom_question.strip().encode("utf-8")).hexdigest()[:8]
        cache_key = f"{url_hash}_{chosen_model}_q_{q_hash}"

    cache_file = analysis_cache_dir / f"{cache_key}.json"
    if cache_file.exists():
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"Failed to read analysis cache {cache_file}: {e}")

    # 3. Execute analysis via tenant BYOK copilot
    try:
        copilot = CopilotFactory.for_tenant(tid)
        result = copilot.analyze_document(
            pdf_path=pdf_path,
            symbol=req.symbol,
            company_name=req.company_name,
            quarter=req.quarter,
            doc_type=req.doc_type,
            model_id=req.model,
            custom_question=req.custom_question,
        )
        # Save cache
        try:
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(result, f, indent=2)
        except Exception as ce:
            logger.warning(f"Failed to save analysis cache: {ce}")

        return result
    except Exception as e:
        logger.error(f"Error analyzing document: {e}")
        raise HTTPException(status_code=500, detail=str(e))
