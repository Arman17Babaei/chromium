# Chromium browser observer

Standalone read-only Playwright/CDP observer within the Chromium source tree. No custom Chromium build needed.

## Run

```bash
cd tools/browser_observer
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
python observe.py --url https://example.com --device 'Pixel 5' --duration 30
```

Omit `--headed` on a headless VM. Events go to `artifacts/browser-events.jsonl`; override using `--output FILE`.

Events: `request`, `response`, `request_failed`, `script_parsed`, `navigation`, `console` (severity only), `page_error` (error type only), `worker`, `service_worker`, `websocket_opened`, session start/end.

Logs strip URL credentials, query strings, and fragments. No bodies, cookies, authorization headers, WebSocket frames, or script contents are captured. URL paths may still contain private identifiers. Do not publish authenticated session logs.

CDP page-target script observation does not fully cover worker parsing. Mobile emulation does not provide Android hardware attestation. This tool does not modify traffic or automate gameplay.

See `docs/browser-observer-vm.md` for VM setup.
