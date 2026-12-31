"""Strict D:\\AI\\workspace sandbox and approval gate."""
from __future__ import annotations

import datetime
from pathlib import Path

AI_ROOT = Path(r"D:\AI").resolve()
WORKSPACE_ROOT = (AI_ROOT / "workspace").resolve()
AUDIT_LOG = (AI_ROOT / "jarvis" / "data" / "audit.log").resolve()


def log_audit(event: str, detail: str) -> None:
    """Append an audit record to D:\\AI\\jarvis\\data\\audit.log."""
    AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().isoformat(timespec="seconds")
    with AUDIT_LOG.open("a", encoding="utf-8") as f:
        f.write(f"[{ts}] {event}: {detail}\n")


def safe_workspace_path(rel_or_abs: str) -> Path:
    """Resolve a path and enforce that it stays strictly inside D:\\AI\\workspace."""
    raw = Path(rel_or_abs)
    candidate = raw.resolve() if raw.is_absolute() else (WORKSPACE_ROOT / raw).resolve()

    if candidate.drive.upper() != "D:":
        log_audit("BLOCKED_DRIVE", f"Rejected non-D path: {candidate}")
        raise PermissionError("Access Denied: सिर्फ़ D: ड्राइव की अनुमति है।")

    try:
        candidate.relative_to(WORKSPACE_ROOT)
    except ValueError as exc:
        log_audit("BLOCKED_PATH", f"Rejected outside-workspace path: {candidate}")
        raise PermissionError("Access Denied: D:\\AI\\workspace के बाहर जाने की अनुमति नहीं है।") from exc

    return candidate


def require_approval(action_desc: str, preview: str = "") -> bool:
    """Block any write/change until the user explicitly approves."""
    print("\n--- मंज़ूरी ज़रूरी है (Approval Gate) ---")
    print(f"एक्शन: {action_desc}")
    if preview:
        print("बदलाव का प्रिव्यू:")
        print(preview[:1500])
    ans = input("क्या मैं यह बदलाव करूँ? ('हाँ' या 'YES' लिखें, अन्यथा रद्द): ").strip().lower()
    approved = ans in {"हाँ", "हा", "yes", "y"}
    log_audit("APPROVAL", f"{action_desc} -> {'APPROVED' if approved else 'DENIED'}")
    return approved


def list_workspace_files() -> list[str]:
    """Read-only listing of files inside D:\\AI\\workspace."""
    WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)
    files = [str(p.relative_to(WORKSPACE_ROOT)) for p in WORKSPACE_ROOT.rglob("*") if p.is_file()]
    log_audit("READ_LIST", f"{len(files)} files listed")
    return files


def read_workspace_file(rel_path: str) -> str:
    """Read a text file strictly inside D:\\AI\\workspace."""
    target = safe_workspace_path(rel_path)
    if not target.exists() or not target.is_file():
        return "फ़ाइल नहीं मिली।"
    log_audit("READ_FILE", str(target))
    return target.read_text(encoding="utf-8", errors="replace")


def write_workspace_file(rel_path: str, content: str) -> str:
    """Write a file inside D:\\AI\\workspace ONLY after explicit user approval."""
    target = safe_workspace_path(rel_path)
    if not require_approval(f"फ़ाइल लिखना/बदलना: {target}", content):
        return "रद्द किया गया: यूज़र की मंज़ूरी नहीं मिली।"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    log_audit("WRITE_FILE", str(target))
    return f"सफलतापूर्वक सेव किया गया: {target}"


def open_approved_url(url: str, online_enabled: bool) -> str:
    """Open a URL in the default browser ONLY if online mode is enabled and approved."""
    import webbrowser

    if not online_enabled:
        log_audit("BLOCKED_ONLINE", f"Blocked URL while offline: {url}")
        return "ब्लॉक किया गया: सिस्टम अभी 100% ऑफ़लाइन मोड में है। पहले 'ऑनलाइन ऑन करो' कहकर अनुमति दें।"
    if not url.startswith(("https://", "http://")):
        return "अमान्य लिंक: केवल http/https लिंक ही खोले जा सकते हैं।"
    if not require_approval(f"ब्राउज़र में लिंक खोलना: {url}"):
        return "रद्द किया गया: यूज़र की मंज़ूरी नहीं मिली।"
    log_audit("OPEN_URL", url)
    webbrowser.open(url)
    return f"ब्राउज़र में खोला गया: {url}"

