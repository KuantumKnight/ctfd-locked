"""Expose an authenticated team TCP instance on a loopback port."""
import argparse
import asyncio
import getpass
import ssl
from urllib.parse import urlsplit

import httpx
from websockets.asyncio.client import connect


async def run(args, api_token):
    for value in (args.platform, args.gateway):
        if urlsplit(value).scheme != "https":
            raise ValueError("Platform and gateway must use HTTPS")
    context = ssl.create_default_context(cafile=args.ca)

    async def handle(reader, writer):
        try:
            async with httpx.AsyncClient(
                verify=context, trust_env=False, timeout=10
            ) as client:
                response = await client.post(
                    args.platform.rstrip("/")
                    + f"/api/v1/locked/instances/{args.instance}/ticket",
                    headers={"Authorization": "Token " + api_token},
                    json={},
                )
                response.raise_for_status()
                ticket = response.json()["data"]["ticket"]
            url = (
                args.gateway.replace("https://", "wss://", 1).rstrip("/")
                + "/_locked/tcp"
            )
            async with connect(
                url,
                ssl=context,
                additional_headers={"Authorization": "Bearer " + ticket},
                max_size=65536,
                proxy=None,
            ) as websocket:

                async def outbound():
                    while data := await reader.read(65536):
                        await websocket.send(data)

                async def inbound():
                    async for data in websocket:
                        writer.write(data)
                        await writer.drain()

                tasks = [asyncio.create_task(f()) for f in (outbound, inbound)]
                await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
        except Exception:
            print(
                "Tunnel connection ended or was denied. Check your instance and access token."
            )
        finally:
            writer.close()
            await writer.wait_closed()

    server = await asyncio.start_server(handle, "127.0.0.1", args.port)
    print(f"Team tunnel listening on 127.0.0.1:{args.port}. Press Ctrl+C to stop.")
    async with server:
        await server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", required=True)
    parser.add_argument("--gateway", required=True)
    parser.add_argument("--instance", type=int, required=True)
    parser.add_argument("--port", type=int, default=1337)
    parser.add_argument("--ca", help="Optional CA certificate file")
    args = parser.parse_args()
    token = getpass.getpass("CTFd personal API token (kept in memory): ")
    try:
        asyncio.run(run(args, token))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
