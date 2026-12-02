#!/usr/bin/env python3
"""Read-only Chromium page, network, and JavaScript metadata observer."""

import argparse
import asyncio
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright


def safe_url(raw: str) -> str:
    """Remove credentials, query strings, and fragments from logged URLs."""
    try:
        parts = urlsplit(raw)
        if parts.scheme in ("http", "https", "ws", "wss"):
            return urlunsplit(
                (parts.scheme, parts.netloc.rsplit("@", 1)[-1], parts.path, "", "")
            )
        if parts.scheme in ("blob", "data", "javascript"):
            return f"{parts.scheme}:<redacted>"
        return raw.split("?", 1)[0].split("#", 1)[0][:256]
    except (TypeError, ValueError):
        return "<invalid-url>"


class EventLog:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.file = path.open("w", encoding="utf-8")
        self.start = time.monotonic()
        self.count = 0

    def write(self, event: str, **fields):
        record = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "elapsed_ms": round((time.monotonic() - self.start) * 1000),
            "event": event,
            **fields,
        }
        self.file.write(json.dumps(record, ensure_ascii=False) + "\n")
        self.file.flush()
        self.count += 1

    def close(self):
        self.file.close()


async def run(args):
    log = EventLog(Path(args.output))
    try:
        async with async_playwright() as pw:
            if args.device not in pw.devices:
                raise ValueError(f"Unknown Playwright device: {args.device!r}")

            browser = await pw.chromium.launch(headless=not args.headed)
            try:
                context = await browser.new_context(
                    **pw.devices[args.device],
                    service_workers="allow",
                )

                # No interception, modification, or collection of request bodies.
                context.on(
                    "request",
                    lambda request: log.write(
                        "request",
                        method=request.method,
                        url=safe_url(request.url),
                        resource_type=request.resource_type,
                    ),
                )
                context.on(
                    "response",
                    lambda response: log.write(
                        "response",
                        url=safe_url(response.url),
                        status=response.status,
                        content_type=response.headers.get("content-type", ""),
                        resource_type=response.request.resource_type,
                    ),
                )
                context.on(
                    "requestfailed",
                    lambda request: log.write(
                        "request_failed",
                        url=safe_url(request.url),
                        failure=(request.failure or "unknown")[:160],
                    ),
                )
                context.on(
                    "serviceworker",
                    lambda worker: log.write(
                        "service_worker", url=safe_url(worker.url)
                    ),
                )

                async def attach_page(page):
                    page.on(
                        "framenavigated",
                        lambda frame: log.write(
                            "navigation", url=safe_url(frame.url)
                        ),
                    )
                    page.on(
                        "console",
                        lambda message: log.write(
                            "console", severity=message.type
                        ),
                    )
                    page.on(
                        "pageerror",
                        lambda error: log.write(
                            "page_error", error_type=type(error).__name__
                        ),
                    )
                    page.on(
                        "worker",
                        lambda worker: log.write(
                            "worker", url=safe_url(worker.url)
                        ),
                    )
                    page.on(
                        "websocket",
                        lambda socket: log.write(
                            "websocket_opened", url=safe_url(socket.url)
                        ),
                    )
                    try:
                        cdp = await context.new_cdp_session(page)
                        cdp.on(
                            "Debugger.scriptParsed",
                            lambda info: log.write(
                                "script_parsed",
                                url=safe_url(info.get("url") or "<inline-or-eval>"),
                                is_module=info.get("isModule"),
                                script_hash=info.get("hash"),
                                source_map_url=safe_url(info.get("sourceMapURL") or ""),
                            ),
                        )
                        await cdp.send("Debugger.enable")
                        # Keep the CDP session alive while the page exists.
                        page._observer_cdp = cdp
                    except Exception as exc:
                        log.write("cdp_attach_failed", reason=type(exc).__name__)

                page = await context.new_page()
                await attach_page(page)
                context.on(
                    "page", lambda new_page: asyncio.create_task(attach_page(new_page))
                )

                log.write(
                    "session_started",
                    url=safe_url(args.url),
                    device=args.device,
                    headed=args.headed,
                    duration_seconds=args.duration,
                )
                try:
                    await page.goto(
                        args.url, wait_until="domcontentloaded", timeout=30000
                    )
                except PlaywrightTimeoutError:
                    log.write("navigation_timeout", url=safe_url(args.url))
                except Exception as exc:
                    log.write("navigation_failed", reason=type(exc).__name__)

                await asyncio.sleep(args.duration)
                log.write("session_ended", total_events=log.count + 1)
            finally:
                await browser.close()
    finally:
        log.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="Page to observe")
    parser.add_argument("--output", default="artifacts/browser-events.jsonl")
    parser.add_argument("--duration", type=int, default=30)
    parser.add_argument("--device", default="Pixel 5")
    parser.add_argument(
        "--headed", action="store_true", help="Display the browser window"
    )
    args = parser.parse_args()
    if args.duration < 1 or args.duration > 3600:
        parser.error("--duration must be between 1 and 3600 seconds")
    if urlsplit(args.url).scheme not in ("http", "https"):
        parser.error("--url must use http:// or https://")
    asyncio.run(run(args))
    print(f"Wrote browser event metadata to {args.output}")


if __name__ == "__main__":
    main()
