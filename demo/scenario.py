"""Deterministic presentation: enroll, grant, mismatch, spoof, disconnect and reconnect."""

import argparse
import time

import httpx


def run(url: str) -> None:
    with httpx.Client(base_url=url, headers={"X-FacePass-Client": "console"}, timeout=20) as client:
        if client.get("/health").json()["mode"] != "demo":
            raise SystemExit("Refusing to run demo scenarios against production")

        def post(path: str, body: dict | None = None) -> dict:
            response = client.post("/api" + path, json=body)
            response.raise_for_status()
            return response.json()

        post("/auth/login", dict(identifier="admin", password="FacePass-Demo-2026!"))

        def wait(session: dict) -> dict:
            for _ in range(150):
                row = client.get("/api/verification/" + session["id"]).json()
                if row["finished_at"]:
                    print(row["state"], row["reason"])
                    return row
                time.sleep(0.1)
            raise RuntimeError("Session timeout")

        wait(post("/enrollment", dict(user_id="demo-1", camera_id="cam-01", consent=True)))
        for scenario in ("match", "mismatch", "spoof", "uncertain"):
            wait(post("/verification", dict(identifier="FP-1001", camera_id="cam-01", demo_result=scenario)))
            time.sleep(1)
        post("/demo/cameras/cam-02/disconnect")
        print("cam-02 disconnected; other sources continue")
        time.sleep(3)
        post("/demo/cameras/cam-02/reconnect")
        print("cam-02 reconnected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    run(parser.parse_args().url)
