import argparse
import json
import os
import socket


def query(payload):
    path = os.environ.get("SWITCHYARD_SOCKET", "/probe/plant.sock")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.connect(path)
        client.sendall(json.dumps(payload).encode() + b"\n")
        client.shutdown(socket.SHUT_WR)
        with client.makefile("rb") as response:
            return json.loads(response.readline())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("request", type=json.loads)
    args = parser.parse_args()
    result = query(args.request)
    print(json.dumps(result))
    raise SystemExit(int("error" in result))
