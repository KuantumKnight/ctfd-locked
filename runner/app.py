import asyncio
import hmac
import json
import os
import re
import ssl
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated

import docker
import httpx
from fastapi import FastAPI, Header, HTTPException, Request, WebSocket
from fastapi.responses import RedirectResponse, StreamingResponse
from pydantic import BaseModel, Field

from .engine import CapacityError, Engine


class Provision(BaseModel):
    version: int = Field(ge=1, le=1)
    generation: int = Field(ge=1)
    template: str = Field(min_length=1, max_length=64)
    flag: str = Field(min_length=1, max_length=256)
    seed: str = Field(min_length=1, max_length=64)
    expires_at: str
    cpu: float = Field(ge=0.1, le=2)
    memory_mb: int = Field(ge=64, le=2048)
    pids: int = Field(ge=16, le=256)


class Lease(BaseModel):
    generation: int = Field(ge=1)
    expires_at: str


class Stop(BaseModel):
    generation: int = Field(ge=1)


def service_auth(authorization):
    secret = os.environ.get("LOCKED_SERVICE_TOKEN", "")
    if len(secret) < 32 or not hmac.compare_digest(
        authorization or "", "Bearer " + secret
    ):
        raise HTTPException(401, "Service authentication required")


def instance_host(host):
    domain = os.environ.get("LOCKED_GATEWAY_DOMAIN", "challenges.localhost")
    match = re.fullmatch(
        r"i([1-9][0-9]*)\." + re.escape(domain), host.split(":")[0].lower()
    )
    if not match:
        raise HTTPException(404, "Unknown challenge host")
    return int(match.group(1))


def platform_ssl():
    context = ssl.create_default_context(cafile=os.environ.get("LOCKED_CA"))
    if os.environ.get("LOCKED_CLIENT_CERT"):
        context.load_cert_chain(
            os.environ["LOCKED_CLIENT_CERT"], os.environ["LOCKED_CLIENT_KEY"]
        )
    return context


async def platform_authorize(token, instance_id, exchange=False):
    base = os.environ.get("LOCKED_PLATFORM_URL", "")
    if not base.startswith("https://") and os.environ.get("LOCKED_ALLOW_HTTP") != "1":
        raise HTTPException(503, "Management TLS is required")
    try:
        async with httpx.AsyncClient(
            verify=platform_ssl(), trust_env=False, timeout=10
        ) as client:
            response = await client.post(
                base.rstrip("/") + "/api/v1/locked/service/authorize",
                headers={
                    "X-Locked-Service-Token": os.environ.get("LOCKED_SERVICE_TOKEN", "")
                },
                json={"token": token, "instance_id": instance_id, "exchange": exchange},
            )
        if response.status_code != 200:
            raise HTTPException(401, "Access expired or revoked")
        return response.json()["data"]
    except httpx.HTTPError:
        raise HTTPException(503, "Authorization service unavailable")


@asynccontextmanager
async def lifespan(app):
    catalog = json.loads(
        Path(os.environ.get("LOCKED_CATALOG", "runner/catalog.json")).read_text()
    )
    app.state.engine = Engine(
        docker.from_env(),
        os.environ.get("LOCKED_RUNNER_STATE", ".data/runner/state.db"),
        catalog,
        int(os.environ.get("LOCKED_RUNNER_CAPACITY", "20")),
    )

    async def reap():
        while True:
            try:
                await asyncio.to_thread(app.state.engine.reconcile)
                events = await asyncio.to_thread(app.state.engine.milestones)
                events.append(
                    {
                        "kind": "heartbeat",
                        "event_id": "heartbeat",
                        "capacity": app.state.engine.capacity,
                    }
                )
                for data in events:
                    async with httpx.AsyncClient(
                        verify=platform_ssl(), trust_env=False, timeout=5
                    ) as client:
                        await client.post(
                            os.environ["LOCKED_PLATFORM_URL"].rstrip("/")
                            + "/api/v1/locked/service/events",
                            headers={
                                "X-Locked-Service-Token": os.environ[
                                    "LOCKED_SERVICE_TOKEN"
                                ]
                            },
                            json=data,
                        )
            except Exception:
                # Keep reaping after temporary Docker/control-plane failures. Never log secrets.
                pass
            await asyncio.sleep(5)

    task = asyncio.create_task(reap())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def private_responses(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.put("/manage/v1/instances/{instance_id}")
def provision(
    instance_id: int,
    spec: Provision,
    request: Request,
    authorization: Annotated[str, Header()] = "",
):
    service_auth(authorization)
    if instance_id < 1:
        raise HTTPException(400)
    try:
        return request.app.state.engine.provision(instance_id, spec.model_dump())
    except CapacityError:
        raise HTTPException(429, "Runner capacity exhausted")
    except ValueError:
        raise HTTPException(409, "Template, generation, or lease is invalid")
    except Exception:
        raise HTTPException(503, "Provisioning failed")


@app.delete("/manage/v1/instances/{instance_id}")
def stop(
    instance_id: int,
    spec: Stop,
    request: Request,
    authorization: Annotated[str, Header()] = "",
):
    service_auth(authorization)
    return request.app.state.engine.stop(instance_id, spec.generation)


@app.patch("/manage/v1/instances/{instance_id}")
def extend(
    instance_id: int,
    spec: Lease,
    request: Request,
    authorization: Annotated[str, Header()] = "",
):
    service_auth(authorization)
    try:
        return request.app.state.engine.extend(
            instance_id, spec.generation, spec.expires_at
        )
    except ValueError:
        raise HTTPException(409, "Lease cannot be extended")


@app.get("/manage/v1/health")
def health(request: Request, authorization: Annotated[str, Header()] = ""):
    service_auth(authorization)
    return request.app.state.engine.reconcile()


@app.post("/_locked/open")
async def open_instance(request: Request):
    instance_id = instance_host(request.headers.get("host", ""))
    # A POST form keeps the one-time ticket out of URLs and access logs.
    from urllib.parse import parse_qs

    body = await request.body()
    if len(body) > 1024:
        raise HTTPException(413)
    data = parse_qs(body.decode())
    token = data.get("ticket", [""])[0]
    authorization = await platform_authorize(token, instance_id, exchange=True)
    if authorization["protocol"] != "web":
        raise HTTPException(400)
    response = RedirectResponse("/", status_code=303)
    response.set_cookie(
        "__Host-locked",
        authorization["token"],
        secure=True,
        httponly=True,
        samesite="lax",
        path="/",
        max_age=1800,
    )
    return response


@app.websocket("/_locked/tcp")
async def tcp(websocket: WebSocket):
    try:
        instance_id = instance_host(websocket.headers.get("host", ""))
        if websocket.headers.get("origin"):
            # This tunnel is a native CLI interface, not a browser cross-origin endpoint.
            raise HTTPException(403)
        bearer = websocket.headers.get("authorization", "")
        if not bearer.startswith("Bearer "):
            raise HTTPException(401)
        authorization = await platform_authorize(bearer[7:], instance_id, exchange=True)
        host, port, protocol = await asyncio.to_thread(
            websocket.app.state.engine.endpoint,
            instance_id,
            authorization["generation"],
        )
        if protocol != "tcp":
            raise HTTPException(400)
        reader, writer = await asyncio.open_connection(host, port)
    except Exception:
        await websocket.close(code=1008)
        return
    await websocket.accept()

    async def incoming():
        while True:
            data = await websocket.receive_bytes()
            if len(data) > 65536:
                raise ValueError("Frame too large")
            writer.write(data)
            await writer.drain()

    async def outgoing():
        while data := await reader.read(65536):
            await websocket.send_bytes(data)

    async def revalidate():
        while True:
            await asyncio.sleep(5)
            await platform_authorize(authorization["token"], instance_id)

    tasks = [asyncio.create_task(f()) for f in (incoming, outgoing, revalidate)]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        writer.close()
        await writer.wait_closed()
        with suppress(Exception):
            await websocket.close()


_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
    "host",
    "authorization",
    "content-length",
    "accept-encoding",
}


@app.api_route(
    "/{path:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
)
async def web_proxy(path: str, request: Request):
    if path.startswith(("manage/", "_locked/")):
        raise HTTPException(404)
    instance_id = instance_host(request.headers.get("host", ""))
    token = request.cookies.get("__Host-locked", "")
    if not token:
        raise HTTPException(401, "Open this instance from its CTFd challenge page")
    authorization = await platform_authorize(token, instance_id)
    try:
        host, port, protocol = await asyncio.to_thread(
            request.app.state.engine.endpoint, instance_id, authorization["generation"]
        )
    except ValueError:
        raise HTTPException(410, "Instance expired")
    if protocol != "web":
        raise HTTPException(400)
    headers = {k: v for k, v in request.headers.items() if k.lower() not in _HOP}
    # Never forward the gateway session or management identity into an intentionally vulnerable app.
    headers["cookie"] = "; ".join(
        f"{k}={v}" for k, v in request.cookies.items() if k != "__Host-locked"
    )
    headers.pop("x-locked-service-token", None)
    query = request.url.query
    url = f"http://{host}:{port}/{path}" + ("?" + query if query else "")
    client = httpx.AsyncClient(timeout=30, trust_env=False)
    try:
        upstream = await client.send(
            client.build_request(
                request.method, url, headers=headers, content=request.stream()
            ),
            stream=True,
        )
    except httpx.HTTPError:
        await client.aclose()
        raise HTTPException(502, "Challenge service unavailable")
    response_headers = {
        k: v
        for k, v in upstream.headers.items()
        if k.lower()
        not in _HOP
        | {
            "set-cookie",
            "content-encoding",
            "age",
            "cache-control",
            "expires",
            "cdn-cache-control",
            "surrogate-control",
            "pragma",
        }
        and not k.lower().startswith("x-accel-")
    }

    async def body():
        try:
            async for chunk in upstream.aiter_bytes():
                yield chunk
        finally:
            await upstream.aclose()
            await client.aclose()

    response = StreamingResponse(
        body(), status_code=upstream.status_code, headers=response_headers
    )
    for cookie in upstream.headers.get_list("set-cookie"):
        # Host-only challenge cookies cannot overwrite the gateway credential or cross instance boundaries.
        if "__host-locked" not in cookie.lower() and not re.search(
            r"(?:^|;)\s*domain=", cookie, re.I
        ):
            response.headers.append("set-cookie", cookie)
    return response
