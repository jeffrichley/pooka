"""Write the web API's OpenAPI document to the path given as the one argument.

It starts a throwaway install, builds the app on it and writes the schema, sorted and
indented, so the web app's generated types (`web/src/api/schema.ts`) can be made from it
and checked against it.
"""

import asyncio
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from pooka.clock import SystemClock
from pooka.config import Config
from pooka.home import Home
from pooka.init import init_home
from pooka.startup import prepare
from pooka.web import create_app


async def schema() -> dict[str, object]:
    """Build the app on a throwaway install and read its OpenAPI document."""
    with TemporaryDirectory() as tmp:
        home = Home(Path(tmp) / "home")
        config = Config.defaults(dev=True, timezone="UTC")
        init_home(home, config)
        state = await prepare(home, config, SystemClock(), preflights=[])
        try:
            return create_app(state).openapi()
        finally:
            await state.close()


def main(target: Path) -> None:
    """Write the schema to `target`."""
    target.write_text(
        json.dumps(asyncio.run(schema()), indent=2, sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
