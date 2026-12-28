from starlette.responses import JSONResponse


class ExcessBody(Exception):
    pass


class UploadLimit:
    def __init__(self, app, *, limit):
        self.app = app
        self.limit = limit

    async def __call__(self, scope, receive, send):
        if (scope["type"] != "http" or scope["method"] != "POST"
            or scope["path"].rstrip("/") != "/api/documents"):
            await self.app(scope, receive, send)
            return
        headers = dict(scope["headers"])
        length = headers.get(b"content-length", b"0")
        if not length.isdigit() or int(length) > self.limit:
            await self.reject(scope, receive, send)
            return
        consumed = 0

        async def bounded_receive():
            nonlocal consumed
            message = await receive()
            consumed += len(message.get("body", b""))
            if consumed > self.limit:
                raise ExcessBody
            return message

        async def checked_send(message):
            # FastAPI converts multipart read errors into a generic 400.
            if consumed > self.limit:
                return
            await send(message)

        try:
            await self.app(scope, bounded_receive, checked_send)
        except ExcessBody:
            pass
        if consumed > self.limit:
            await self.reject(scope, receive, send)

    @staticmethod
    async def reject(scope, receive, send):
        await JSONResponse({"detail": "File exceeds upload limit"}, status_code=413)(scope, receive, send)
