import asyncio
import json
from pathlib import Path


def read_catalog(path: Path) -> dict[str, dict]:
    nodes = {}

    def visit(node, parent=None):
        if not isinstance(node, dict):
            raise ValueError("Invalid catalog node")
        key = node.get("id")
        if (
            not isinstance(key, str)
            or not key
            or ":" in key
            or len(key.encode()) > 40
            or key in nodes
        ):
            raise ValueError("Invalid or duplicate catalog ID")
        title = node.get("title")
        if not isinstance(title, str) or not title.strip() or len(title) > 80:
            raise ValueError("Invalid title")
        node["parent_id"] = parent
        nodes[key] = node
        if parent is None:
            node.setdefault("type", "category")
        if (
            node.get("type") == "category"
            and isinstance(node.get("items"), list)
            and len(node["items"]) <= 95
        ):
            for child in node["items"]:
                visit(child, key)
        elif parent and node.get("type") == "product":
            price = node.get("price")
            description = node.get("description", "")
            if (
                type(price) is not int
                or not 0 < price <= 2147483647
                or not isinstance(description, str)
                or len(description) > 1000
            ):
                raise ValueError("Invalid product")
        else:
            raise ValueError("Invalid category")

    visit(json.loads(path.read_text("utf-8")))
    return nodes


class Catalog:
    def __init__(self, path: Path):
        self.path = path
        self.nodes = {}

    async def reload(self):
        self.nodes = await asyncio.to_thread(read_catalog, self.path)

    @property
    def root(self):
        return next(iter(self.nodes.values()))
