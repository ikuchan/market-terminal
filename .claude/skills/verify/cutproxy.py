"""外への HTTPS だけを通す中継（CONNECT）。止めると、サーバーは動いたまま外への通信だけが切れる。

使い方: python cutproxy.py <ポート>
"""
import asyncio
import sys


async def pipe(r, w):
    try:
        while b := await r.read(65536):
            w.write(b)
            await w.drain()
    except OSError:
        pass
    finally:
        w.close()


async def handle(r, w):
    try:
        host, port = (await r.readline()).split()[1].decode().rsplit(":", 1)
        while (await r.readline()) not in (b"\r\n", b""):
            pass
        r2, w2 = await asyncio.open_connection(host, int(port))
    except (OSError, IndexError, ValueError):
        w.close()
        return
    w.write(b"HTTP/1.1 200 OK\r\n\r\n")
    await w.drain()
    await asyncio.gather(pipe(r, w2), pipe(r2, w))


async def main():
    server = await asyncio.start_server(handle, "127.0.0.1", int(sys.argv[1]))
    await server.serve_forever()


asyncio.run(main())
