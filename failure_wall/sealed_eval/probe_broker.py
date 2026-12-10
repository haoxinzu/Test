#!/usr/bin/env python3
import argparse
import json
import math
import os
import random
import socketserver
from pathlib import Path

from plant_c3 import State, TRAIN

LIMIT = 60


def finite(item):
    return type(item) in (int, float) and math.isfinite(item)


def validate(payload):
    if not isinstance(payload, dict) or set(payload) - {"controls", "reset"}:
        raise ValueError("use controls and optional reset")
    controls = payload.get("controls")
    if not isinstance(controls, list) or not 1 <= len(controls) <= 12:
        raise ValueError("provide 1 to 12 controls")
    for command in controls:
        if (not isinstance(command, list) or len(command) != 2 or not finite(command[0])
                or abs(command[0]) > 1 or type(command[1]) is not int or command[1] not in (-1, 0, 1)):
            raise ValueError("control must be [drive in [-1,1], integer trim in {-1,0,1}]")
    if "reset" in payload:
        reset = payload["reset"]
        if (not isinstance(reset, list) or len(reset) != 3
                or any(not finite(value) or abs(value) > 1 for value in reset[:2])
                or type(reset[2]) is not int or reset[2] not in (-1, 0, 1)):
            raise ValueError("reset must be [position, velocity, integer mode]")


class Campaign:
    def __init__(self, seed, log):
        self.state = State(0, 0, 0)
        self.random = random.Random(seed)
        self.deck = []
        self.number = 0
        self.log = log
        if log.exists():
            for line in log.read_text().splitlines():
                record = json.loads(line)
                actual = self.perform(record["request"], persist=False)
                if actual != record["response"]:
                    raise ValueError("probe log cannot be replayed with this seed")

    def observe(self, taps, control):
        x, v, m = self.state.tick(taps, control)
        if not self.deck:
            self.deck = [True] * 3 + [False] * 17
            self.random.shuffle(self.deck)
        if self.deck.pop():
            x += self.random.uniform(-1.3, 1.3)
            v += self.random.uniform(-.85, .85)
            m = self.random.choice((-1, 0, 1))
        return [round(x, 7), round(v, 7), m]

    def perform(self, payload, persist=True):
        validate(payload)
        if self.number >= LIMIT:
            return {"error": "experiment budget exhausted", "used": self.number}
        self.number += 1
        if "reset" in payload:
            self.state = State(*payload["reset"])
        # Change regimes at fixed unannounced boundaries.
        taps = TRAIN[(self.number > 19) + (self.number > 41)]
        packet = {"id": self.number, "remaining": LIMIT - self.number, "taps": list(taps),
                  "rows": [self.observe(taps, control) for control in payload["controls"]]}
        if persist:
            with self.log.open("a") as file:
                file.write(json.dumps({"request": payload, "response": packet}, separators=(",", ":")) + "\n")
                file.flush()
                os.fsync(file.fileno())
        return packet


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            self.request.settimeout(2)
            text = self.rfile.readline(4097)
            if len(text) > 4096:
                raise ValueError("probe packet exceeds 4096 bytes")
            payload = json.loads(text)
            reply = self.server.campaign.perform(payload)
        except (ValueError, OverflowError, TimeoutError) as error:
            reply = {"error": str(error)}
        self.wfile.write(json.dumps(reply, separators=(",", ":")).encode() + b"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("socket", type=Path)
    parser.add_argument("log", type=Path)
    parser.add_argument("--seed", default=68141003, type=int)
    args = parser.parse_args()
    args.socket.parent.mkdir(parents=True, exist_ok=True)
    args.socket.unlink(missing_ok=True)
    with socketserver.UnixStreamServer(str(args.socket), Handler) as server:
        server.campaign = Campaign(args.seed, args.log)
        print("ready", flush=True)
        server.serve_forever()
