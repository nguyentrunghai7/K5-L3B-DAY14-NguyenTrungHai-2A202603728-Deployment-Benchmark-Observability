"""Verify previously built Part 2 images and the running Part 5 Compose stack."""

import json
from pathlib import Path
import subprocess
import sys
import time

from verify_parts_1245 import ROOT, OUT, request, save


def docker(*args, cwd=ROOT):
    return subprocess.check_output(
        ["docker", *args], cwd=cwd, text=True, stderr=subprocess.STDOUT
    )


def wait(port, path="/health"):
    for _ in range(100):
        try:
            response = request(port, path)
            if response["status"] == 200:
                return response
        except OSError:
            pass
        time.sleep(0.2)
    raise RuntimeError(f"Port {port} not ready")


def main():
    results = {}
    for tag, port in (("develop", 18120), ("advanced", 18121)):
        image = "my-agent:" + tag
        name = "day14-verify-" + tag
        results[tag + "_image"] = json.loads(docker("image", "inspect", image))[0]
        # Save only useful image metadata, not the full filesystem manifest.
        results[tag + "_image"] = {
            k: results[tag + "_image"][k] for k in ("Id", "Size", "Created")
        }
        docker(
            "run", "-d", "--rm", "--name", name, "-p", f"127.0.0.1:{port}:8000", image
        )
        try:
            results[tag + "_health"] = wait(port)
            results[tag + "_ask"] = (
                request(port, "/ask?question=What%20is%20Docker", {})
                if tag == "develop"
                else request(port, "/ask", {"question": "What is Docker?"})
            )
            assert results[tag + "_ask"]["status"] == 200
        finally:
            docker("stop", name)
    results["docker_images"] = docker("images", "--no-trunc", "my-agent")
    results["reduction_percent"] = round(
        (1 - results["advanced_image"]["Size"] / results["develop_image"]["Size"])
        * 100,
        2,
    )
    save("part2-images.json", results)
    (OUT / "part2-docker-images.txt").write_text(
        results["docker_images"], encoding="utf-8"
    )

    part2 = ROOT / "02-docker/production"
    prefix2 = ("compose", "-p", "k5-day14-docker")
    results2 = {"services": docker(*prefix2, "config", "--services", cwd=part2)}
    results2["health"] = wait(80)
    results2["ask"] = request(80, "/ask", {"question": "Explain microservices"})
    results2["compose_ps"] = docker(*prefix2, "ps", cwd=part2)
    assert results2["ask"]["status"] == 200
    save("part2-compose.json", results2)

    part5 = ROOT / "05-scaling-reliability/production"
    prefix5 = ("compose", "-p", "k5-day14-scaling")
    wait(8080)
    original = subprocess.check_output(
        [sys.executable, "test_stateless.py"], cwd=part5, text=True
    )
    (OUT / "part5-test-stateless.txt").write_text(original, encoding="utf-8")
    session = None
    responses = []
    for i in range(10):
        item = request(
            8080, "/chat", {"question": f"Request {i + 1}", "session_id": session}
        )
        assert item["status"] == 200 and item["body"]["storage"] == "redis"
        session = item["body"]["session_id"]
        responses.append(item)
    history = request(8080, f"/chat/{session}/history")
    assert history["body"]["count"] == 20
    instances = sorted({r["body"]["served_by"] for r in responses})
    assert len(instances) == 3, instances
    ids = docker(*prefix5, "ps", "-q", "agent", cwd=part5).split()
    victim = ids[0]
    docker("stop", victim)
    try:
        after = [
            request(
                8080,
                "/chat",
                {
                    "question": "Continue after stopping one instance",
                    "session_id": session,
                },
            )
            for _ in range(3)
        ]
        assert all(r["status"] == 200 for r in after)
        after_history = request(8080, f"/chat/{session}/history")
        assert after_history["body"]["count"] == 20
        assert any(
            m["content"] == "Request 10" for m in after_history["body"]["messages"]
        )
        save(
            "part5-scaling.json",
            {
                "responses": responses,
                "instances": instances,
                "history": history,
                "stopped_container": victim,
                "after_stop": after,
                "history_after_stop": after_history,
                "compose_ps_after_stop": docker(*prefix5, "ps", cwd=part5),
            },
        )
    finally:
        docker("start", victim)
    print("Docker image, Compose, three-instance and stopped-instance checks passed")


if __name__ == "__main__":
    main()
