from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .activity import activity_hub
from .auth import router as auth_router
from .db import init_db
from .documents import router as doc_router
from .chat import router as chat_router
from .mcp import router as mcp_router
from .admin import router as admin_router


def create_app() -> FastAPI:
    app = FastAPI(title="Collab-QA API", version="0.1.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth_router)
    app.include_router(doc_router)
    app.include_router(chat_router)
    app.include_router(mcp_router)
    app.include_router(admin_router)

    @app.on_event("startup")
    def _startup() -> None:
        init_db()

    @app.websocket("/chat/activity_ws")
    async def activity_ws(websocket: WebSocket, session_id: str) -> None:
        await websocket.accept()
        queue = activity_hub.subscribe(session_id)
        try:
            while True:
                event = await queue.get()
                await websocket.send_json(event)
        except WebSocketDisconnect:
            activity_hub.unsubscribe(session_id, queue)

    return app


app = create_app()
