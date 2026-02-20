"""
WebshopEnvServer
"""

import os
from typing import Optional, Tuple

import gym
from web_agent_site.envs import WebAgentTextEnv


class WebshopEnvServer:
    """
    WebshopEnvServer
    """

    def __init__(self) -> None:
        self._max_id = 0
        self.env = {}
        self.ls = []
        self.sz = 8000
        self.now = -1

    def create(self) -> int:
        env_idx = self._max_id
        import random
        import time

        random.seed(time.time())
        idx = random.randint(0, 48950076)
        print(f"-------Env {idx} created--------")
        if len(self.env) == self.sz:
            self.now = self.now + 1
            if self.now == self.sz:
                self.now = 0
            return self.ls[self.now]

        dataset = os.environ.get("WEBSHOP_DATASET", "small").strip().lower()
        num_products_env = os.environ.get("WEBSHOP_NUM_PRODUCTS")
        if num_products_env is not None:
            raw = num_products_env.strip().lower()
            if raw in {"none", "all", "full"}:
                num_products = None
            else:
                num_products = int(raw)
        else:
            # For WebShop, `num_products` selects which Lucene index is used:
            # - 1000  -> search_engine/indexes_1k
            # - None  -> search_engine/indexes (full)
            num_products = None if dataset in {"all", "full"} else 1000

        print(f"WEBSHOP_DATASET={dataset} WEBSHOP_NUM_PRODUCTS={num_products}")

        self.env[idx] = gym.make(
            "WebAgentTextEnv-v0",
            observation_mode="text",
            num_products=num_products,
        )
        self.env[idx].reset()
        self._max_id += 1
        self.ls.append(idx)
        return idx

    def step(self, env_idx, action: str):
        return self.env[env_idx].step(action)

    def get_available_actions(self, env_idx):
        """
        Return:
            {'has_search_bar': True, 'clickables': ['search']}
        """
        return self.env[env_idx].get_available_actions()

    def get_image(self, env_idx):
        """
        Return:
            tensor()
        """
        return self.env[env_idx].get_image()

    def get_image_url(self, env_idx) -> Optional[str]:
        """Return current product image URL if present in the HTML."""
        state = self.env[env_idx].state
        html = state.get("html") if isinstance(state, dict) else None
        if not isinstance(html, str) or not html:
            return None
        return _extract_product_image_url(html)

    def get_image_bytes(self, env_idx) -> Optional[Tuple[bytes, str, str]]:
        """Download and return (bytes, content_type, url) for current product image."""
        url = self.get_image_url(env_idx)
        if not url:
            return None
        return _download_image(url)

    def get_instruction_text(self, env_idx):
        """
        Return:
            Instruction: Find me slim fit, machine wash women's jumpsuits,
            rompers & overalls with short sleeve, high waist, polyester spandex for
            daily wear with color: green stripe, and size: large, and price lower than
            60.00 dollars
        """
        return self.env[env_idx].get_instruction_text()

    def observation(self, env_idx):
        """
        Return:
            "WebShop [SEP] Instruction: [SEP] Find me slim fit, machine wash women's
            jumpsuits, rompers & overalls with short sleeve, high waist, polyester
            spandex for daily wear with color: green stripe, and size: large, and
            price lower than 60.00 dollars [SEP] Search"
        """
        return self.env[env_idx].observation

    def state(self, env_idx):
        """
        Return
            {
                'url': '',
                'html': '',
                'instruction_text': ""
            }
        """
        return self.env[env_idx].state

    def reset(self, env_idx, session_id: Optional[int]):
        return self.env[env_idx].reset(session=session_id)

    def __del__(self):
        for idx in self.ls:
            self.env[idx].close
            print(f"-------Env {idx} closed--------")


webshop_env_server = WebshopEnvServer()


def _extract_product_image_url(html: str) -> Optional[str]:
    """Extract product image URL from HTML.

    WebShop templates set the main image element as: id="product-image" src="<url>".
    We parse via regex to avoid adding a bs4 dependency to the FastAPI server.
    """
    import re

    # Match: <img ... id="product-image" ... src="...">
    # (order can vary, so search in a small window around the id attribute)
    m = re.search(r"""id\s*=\s*["']product-image["'][^>]{0,800}""", html, flags=re.IGNORECASE)
    if not m:
        return None
    chunk = m.group(0)
    src = re.search(r"""src\s*=\s*["']([^"']+)["']""", chunk, flags=re.IGNORECASE)
    if not src:
        return None
    return src.group(1)


def _download_image(url: str) -> Tuple[bytes, str, str]:
    """Download image bytes with a conservative timeout/size cap."""
    import mimetypes
    from urllib.request import Request, urlopen

    req = Request(
        url,
        headers={
            # Avoid some CDNs returning 403 without a UA.
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36",
        },
    )
    # 10MB cap (defensive); adjust if needed.
    max_bytes = 10 * 1024 * 1024
    with urlopen(req, timeout=15) as resp:
        content_type = resp.headers.get("Content-Type") or ""
        data = resp.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError(f"image too large (> {max_bytes} bytes)")
    if not content_type:
        guessed, _ = mimetypes.guess_type(url)
        content_type = guessed or "application/octet-stream"
    return data, content_type, url
