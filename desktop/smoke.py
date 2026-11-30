"""Exercise installed desktop artifacts without any external requests."""

import argparse
import json
import os
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener


def check_server(binary: Path) -> None:
    with tempfile.TemporaryDirectory() as directory, subprocess.Popen(
        [str(binary), directory], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    ) as process, ThreadPoolExecutor(max_workers=1) as reader:
        line = reader.submit(process.stdout.readline)
        try:
            port = int(line.result(timeout=30))
            origin = f"http://127.0.0.1:{port}"
            open_url = build_opener(ProxyHandler({})).open

            def get(path: str) -> bytes:
                with open_url(origin + path, timeout=5) as response:
                    return response.read()

            assert json.loads(get("/api/v1/health")) == {"status": "ok"}
            asset = re.search(rb'src="(/assets/[^"]+\.js)"', get("/"))
            assert asset and get(asset[1].decode())
            data = json.dumps({
                "mode": "metro",
                "traffic_mode": "static",
                "destination": {"lng": 121.4737, "lat": 31.2304},
                "max_duration_min": 15,
                "contour_interval_min": 5,
            }).encode()

            def post(path: str, request_origin: str = origin) -> dict:
                request = Request(origin + path, data=data, headers={
                    "Content-Type": "application/json", "Origin": request_origin,
                })
                with open_url(request, timeout=10) as response:
                    return json.load(response)

            base = "/api/v1/isochrones"
            network = post(base + "/estimate")["metro_network"]
            assert network["city_name"] == "上海市" and network["station_count"] >= 400

            try:
                post(base + "/estimate", "https://example.invalid")
            except HTTPError as error:
                if error.code != 403:
                    raise
            else:
                raise AssertionError("Cross-origin mutation was accepted")

            job_id = post(base + "/jobs")["job_id"]
            assert b'"status": "completed"' in get(f"{base}/jobs/{job_id}/events")
            result = json.loads(get(f"{base}/jobs/{job_id}/result"))
            assert result["request_count"] == 0
            assert next(sample for sample in result["samples"] if sample["id"] == "0:0")["duration_s"] == 0
            history = json.loads(get(f"{base}/history/{job_id}"))
            assert history["result"]["request_count"] == 0
            assert (Path(directory) / "queries.sqlite3").exists()
            process.stdin.close()
            assert process.wait(timeout=10) == 0
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["server", "app"])
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()

    # Even a workstation with credentials in the environment can run this smoke test.
    os.environ.pop("AMAP_WEB_SERVICE_KEY", None)
    if args.kind == "server":
        check_server(args.binary.resolve())
    else:
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run([str(args.binary.resolve()), "--smoke-test", directory], check=True, timeout=75)
            assert (Path(directory) / "queries.sqlite3").is_file()
    print(f"Installed {args.kind} smoke test passed.")


if __name__ == "__main__":
    main()
