"""Run against a dedicated, idle Splash 1.9.3-m1.rc2 server on loopback."""

import argparse
import base64
import http.client
import json
import re
import struct
import zlib

MODEL = "unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF:UD-Q4_K_XL"
CHAT = "/v1/chat/completions"


def require(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def request(path, body=None, drop=False):
    conn = http.client.HTTPConnection("127.0.0.1", args.port, timeout=240)
    try:
        conn.request(
            "POST" if body else "GET",
            path,
            json.dumps(body) if body else None,
            {"Content-Type": "application/json"},
        )
        r = conn.getresponse()
        require(r.status == 200, (r.status, r.read(500)) if r.status != 200 else "")
        if drop:
            require(r.readline().startswith(b"data: "), "no stream to drop")
            r.close()
            return
        if body and body.get("stream"):
            frames = [line[6:].strip() for line in r if line.startswith(b"data: ")]
            require(frames and frames.pop() == b"[DONE]", "missing DONE")
            chunks = [json.loads(f) for f in frames]
            require(
                len({c["id"] for c in chunks}) == 1
                and all(c["model"] == MODEL for c in chunks),
                "stream identity",
            )
            choices = [choice for c in chunks for choice in c["choices"]]
            require(
                [c.get("finish_reason") for c in choices if c.get("finish_reason")]
                == ["stop"],
                "bad finish",
            )
            require(chunks[-1]["usage"]["completion_tokens"] > 0, "missing usage")
            return "".join(c["delta"].get("content") or "" for c in choices).strip()
        return json.load(r)
    finally:
        conn.close()


def ask(text, **extra):
    return dict(
        model=MODEL,
        temperature=0,
        max_completion_tokens=256,
        thinking_token_budget=16,
        messages=[{"role": "user", "content": text}],
        **extra,
    )


def answer(payload, expected):
    data = request(CHAT, payload)
    choice = data["choices"][0]
    got = choice["message"]["content"].strip()
    require(
        got == expected and choice["finish_reason"] == "stop",
        (got, expected, choice["finish_reason"]),
    )
    usage = data["usage"]
    cached = usage["prompt_tokens_details"]["cached_tokens"]
    print("answer", got, "prompt", usage["prompt_tokens"], "cached", cached, flush=True)
    return usage["prompt_tokens"], cached


def image_data(red):
    def chunk(name, data):
        return (
            struct.pack(">I", len(data))
            + name
            + data
            + struct.pack(">I", zlib.crc32(name + data))
        )

    pixel = b"\xff\x00\x00" if red else b"\x00\x00\xff"
    raw = (b"\0" + pixel * 336) * 336
    png = b"\x89PNG\r\n\x1a\n" + chunk(
        b"IHDR", struct.pack(">2I5B", 336, 336, 8, 2, 0, 0, 0)
    )
    png += chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    return "data:image/png;base64," + base64.b64encode(png).decode()


def check_restart(before, phase):
    prompt = (
        "The record says alpha is 6127 and beta is 9048.\n" + "This is filler. " * 510
    )
    prompt += (
        "Give the value of alpha from the record. Reply with only its four digits."
    )
    taken = before["disk"]["taken_back"]
    print(phase, "startup", taken, flush=True)
    reply = request(CHAT, ask(prompt))
    answer = reply["choices"][0]
    require(
        answer["finish_reason"] == "stop"
        and answer["message"]["content"].strip() == "6127",
        "restart answer",
    )
    usage = reply["usage"]
    details = usage["prompt_tokens_details"]
    require(usage["prompt_tokens"] == 2086, usage)
    print(phase, "answer 6127", details, flush=True)
    after = request("/status")
    if phase == "cold":
        require(
            taken["states"] == 0 and details["cached_tokens"] == 0,
            "unexpected warm start",
        )
        points = after["disk"]["write_behind"]
        require(points["waiting"] + points["durable"] >= 1, points)
        return
    require(
        taken["states"] >= 1 and taken["kv_blocks"] >= 1 and taken["left_behind"] == 0,
        taken,
    )
    require(details["state_source"] == "disk" and not details["lost_state"], details)
    hits = after["state"]["disk_hits"] - before["state"]["disk_hits"]
    restored = (
        after["cache"]["kv_disk_hit_tokens"] - before["cache"]["kv_disk_hit_tokens"]
    )
    reused = after["cache"]["reused_tokens"] - before["cache"]["reused_tokens"]
    print("disk state hits", hits, "restored", restored, "reused", reused, flush=True)
    require(
        hits >= 1 and min(restored, reused, details["cached_tokens"]) >= 2080,
        "insufficient disk reuse",
    )
    print("PASS restart", flush=True)


def main():
    status = request("/status")
    require(
        status["ready"] and status["vision"] is args.vision, "unexpected server mode"
    )
    require([m["id"] for m in request("/v1/models")["data"]] == [MODEL], "wrong target")
    if args.restart_phase:
        return check_restart(status, args.restart_phase)
    question = "What is 6 times 7? Answer with only the number."
    pair = [
        ask(
            question,
            reasoning_effort="high",
            chat_template_kwargs={"reasoning_effort": e},
        )
        for e in ("off", "none")
    ]
    prompts = [request("/apply-template", body)["prompt"] for body in pair]
    require(
        prompts[0] == prompts[1]
        and re.search(r'"reasoning_effort"\s*:\s*"low"', prompts[0]),
        "effort alias",
    )
    require(
        answer(pair[0], "42")[0] == answer(pair[1], "42")[0], "prompt length changed"
    )
    print("nested off and none agree at low")
    if args.vision:
        for color in ("red", "blue"):
            content = [
                {"type": "image_url", "image_url": {"url": image_data(color == "red")}},
                {
                    "type": "text",
                    "text": "What color is this image? Answer with just the lowercase color name.",
                },
            ]
            answer(ask(content), color)
        answer(ask(question), "42")
        print("PASS text/image/image/text")
        return
    require(
        request(
            CHAT, ask(question, stream=True, stream_options={"include_usage": True})
        )
        == "42",
        "SSE text",
    )
    print("SSE passed")
    prompt = (
        "The record says alpha is 6127 and beta is 9048.\n" + "This is filler. " * 510
    )
    prompt += (
        "Give the value of alpha from the record. Reply with only its four digits."
    )
    count, _ = answer(ask(prompt), "6127")
    _, repeated = answer(ask(prompt), "6127")
    _, changed = answer(
        ask(prompt + " Correction: give beta instead. Return four digits only."), "9048"
    )
    require(count > 2000 and min(repeated, changed) >= 1024, "prefix reuse")
    # Cross both index thresholds, including the 6144-token shortlist.
    long_prompt = "The vault code is 7319.\n" + "This is filler. " * 1600
    long_prompt += "What is the vault code? Reply with just the four digits."
    count, _ = answer(ask(long_prompt), "7319")
    again, cached = answer(ask(long_prompt), "7319")
    require(6144 < count == again < 7936 and cached >= 6144, "index boundary or replay")
    tool = {
        "type": "function",
        "function": {
            "name": "record_probe",
            "description": "Record ok and return the code.",
            "strict": True,
            "parameters": {
                "type": "object",
                "properties": {"value": {"type": "string", "const": "ok"}},
                "required": ["value"],
                "additionalProperties": False,
            },
        },
    }
    body = ask(
        "Use record_probe with value ok and return only the code it gives you.",
        tools=[tool],
        tool_choice={"type": "function", "function": {"name": "record_probe"}},
    )
    reply = request(CHAT, body)["choices"][0]
    msg = reply["message"]
    (call,) = msg["tool_calls"]
    require(
        reply["finish_reason"] == "tool_calls"
        and call["id"]
        and call["function"]["name"] == "record_probe"
        and json.loads(call["function"]["arguments"]) == {"value": "ok"},
        "wrong tool call",
    )
    del body["tool_choice"]
    body["messages"] += [
        msg,
        {"role": "tool", "tool_call_id": call["id"], "content": "8675"},
    ]
    answer(body, "8675")
    request(
        CHAT, ask("List the numbers 1 through 200 in order.", stream=True), drop=True
    )
    answer(ask("What is 13 plus 14? Reply only with the number."), "27")
    require(request("/status")["ready"], "server no longer ready")
    print(
        "PASS text, stream, changed suffix, strict tool and response after disconnect"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--vision", action="store_true")
    parser.add_argument("--restart-phase", choices=("cold", "replay"))
    args = parser.parse_args()
    main()
