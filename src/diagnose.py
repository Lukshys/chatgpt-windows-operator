"""Check MCP discovery or run an owner-approved Calculator first run."""

import argparse
import asyncio
import base64
import json
from pathlib import Path
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from catalog import InstalledApplicationCatalog, legacy_ref
from settings import app_root


TOOLS = {"discover_apps", "acquire", "launch_app", "list_windows", "bind_window", "capture_window", "mouse",
         "inspect_controls", "click_control", "drag", "type_text", "type_keyboard", "read_focused_text",
         "press_key", "release", "stop", "status"}


async def diagnose(path, *, calculator=False, output=None):
    command = StdioServerParameters(command=sys.executable,
                                   args=["-E", "-s", "-B", str(Path(__file__).with_name("server.py")),
                                         "--settings", str(path)])
    async with asyncio.timeout(130 if calculator else 30), stdio_client(command) as streams, ClientSession(*streams) as client:
        await client.initialize()
        if {tool.name for tool in (await client.list_tools()).tools} != TOOLS:
            raise RuntimeError("The MCP catalog is incomplete.")

        async def call(name, **args):
            result = await client.call_tool(name, args)
            if result.isError or not result.content:
                raise RuntimeError("An MCP tool returned an error.")
            metadata = json.loads(result.content[0].text)
            if metadata["status"] != "ok":
                raise RuntimeError(metadata.get("reason", "Tool denied"))
            return metadata, result.content[1:]

        discovery, _ = await call("discover_apps")
        status, _ = await call("status")
        if status["active"]:
            raise RuntimeError("A new worker unexpectedly has a live lease.")
        print(f"MCP ready. Locally authorised apps available to the client: {len(discovery['apps'])}.")
        if not calculator:
            return
        ticket = None
        try:
            ref = legacy_ref(InstalledApplicationCatalog().catalog(), "calculator")
            if not ref or not any(app["app"] == ref for app in discovery["apps"]):
                raise RuntimeError("Enable Calculator in local Setup to run this optional diagnostic.")
            acquired, _ = await call("acquire", app=ref)
            ticket = acquired["ticket"]
            launched, _ = await call("launch_app", ticket=ticket)
            window_id = launched.get("window_id")
            until = asyncio.get_running_loop().time() + 5
            while not window_id and asyncio.get_running_loop().time() < until:
                windows, _ = await call("list_windows", ticket=ticket)
                if len(windows["windows"]) == 1:
                    window_id = windows["windows"][0]["window_id"]
                else:
                    await asyncio.sleep(0.2)
            if not window_id:
                raise RuntimeError("Close extra Calculator windows and retry.")
            await call("bind_window", ticket=ticket, window_id=window_id)
            await call("press_key", ticket=ticket, key="ESC")
            await call("type_text", ticket=ticket, text="7*8")
            await call("press_key", ticket=ticket, key="ENTER")
            await asyncio.sleep(0.2)
            _, images = await call("capture_window", ticket=ticket, window_id=window_id)
            if len(images) != 1 or images[0].type != "image":
                raise RuntimeError("Calculator did not return a window image.")
            if output:
                with output.open("xb") as image:
                    image.write(base64.b64decode(images[0].data, validate=True))
            print("Calculator capture received. Verify the real display shows 56.")
        finally:
            if ticket:
                try:
                    await call("release", ticket=ticket)
                except RuntimeError:
                    await call("stop")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--calculator-test", action="store_true")
    parser.add_argument("--settings", type=Path, default=app_root() / "settings.json")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--wait", action="store_true", help="Keep the diagnostic console open.")
    args = parser.parse_args()
    try:
        if args.smoke:
            with tempfile.TemporaryDirectory(prefix="operator-diagnostics-") as folder:
                asyncio.run(diagnose(Path(folder) / "settings.json"))
        else:
            asyncio.run(diagnose(args.settings, calculator=args.calculator_test, output=args.output))
    except (OSError, ValueError, RuntimeError, TimeoutError) as error:
        print(f"Diagnostic failed. {error}", file=sys.stderr)
        raise SystemExit(1) from None
    finally:
        if args.wait:
            input("Press Enter to close.")


if __name__ == "__main__":
    main()
