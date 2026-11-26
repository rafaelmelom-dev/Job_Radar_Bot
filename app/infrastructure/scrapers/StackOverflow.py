import asyncio
from dataclasses import asdict, dataclass

import pandas as pd
from playwright.async_api import Browser, BrowserContext, Page, async_playwright
from playwright_stealth import Stealth

HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Sec-Ch-Ua": '"Chromium";v="131", "Not_A Brand";v="24"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
    "Upgrade-Insecure-Requests": "1",
}

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


@dataclass
class TagInfo:
    nome: str
    quantidade_perguntas: int
    descricao: str
    link: str


async def create_browser(p) -> Browser:
    """Inicia o browser com args anti-detecção (janela visível, mais difícil de barrar)."""
    return await p.chromium.launch(
        headless=True,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--start-maximized",
            "--no-default-browser-check",
        ],
    )


async def create_context(browser: Browser) -> BrowserContext:
    """Cria contexto com fingerprint brasileiro e headers customizados."""
    return await browser.new_context(
        viewport={"width": 1366, "height": 768},
        screen={"width": 1366, "height": 768},
        locale="pt-BR",
        timezone_id="America/Sao_Paulo",
        geolocation={"latitude": -18.7289, "longitude": -47.4994},  # Monte Carmelo
        permissions=["geolocation"],
        color_scheme="light",
        device_scale_factor=1,
        has_touch=False,
        is_mobile=False,
        user_agent=USER_AGENT,
        extra_http_headers=HEADERS,
    )


async def apply_stealth(context: BrowserContext) -> None:
    """Aplica stealth para evitar detecção de automação."""
    stealth = Stealth()
    await stealth.apply_stealth_async(context)


async def aguardar_cloudflare(page: Page, tentativas: int = 10) -> bool:
    """Espera a verificação passar. Retorna False se continuar bloqueado."""
    for _ in range(tentativas):
        titulo = (await page.title()).lower()
        if "just a moment" not in titulo and "um momento" not in titulo:
            return True
        print("[AVISO] Verificação do Cloudflare... resolva na janela se aparecer captcha.")
        await asyncio.sleep(3)
    return False


async def navigate_to_tags(page: Page, pagina: int) -> None:
    """Navega para a página de tags populares do Stack Overflow."""
    url = f"https://stackoverflow.com/tags?tab=popular&page={pagina}"
    await page.goto(url, wait_until="domcontentloaded", timeout=60000)
    if not await aguardar_cloudflare(page):
        raise RuntimeError("bloqueado pelo Cloudflare")
    await page.wait_for_selector("#tags-browser .js-tag-cell", state="visible", timeout=15000)

async def extract_tags(page: Page) -> list[TagInfo]:
    """Extrai as tags da página atual."""
    resultado: list[TagInfo] = []
    cards = page.locator("#tags-browser .js-tag-cell")

    for i in range(await cards.count()):
        card = cards.nth(i)
        link_tag = card.locator("a.post-tag").first
        nome = (await link_tag.text_content() or "").strip()
        href = await link_tag.get_attribute("href") or ""

        qtd_texto = await card.locator(".fs-caption").first.text_content() or ""
        qtd = int("".join(c for c in qtd_texto if c.isdigit()))

        desc_loc = card.locator("div.v-truncate4")
        descricao = (
            (await desc_loc.first.text_content() or "").strip()
            if await desc_loc.count()
            else ""
        )

        resultado.append(
            TagInfo(
                nome=nome,
                quantidade_perguntas=qtd,
                descricao=descricao,
                link=f"https://stackoverflow.com{href}",
            )
        )
    return resultado


def print_tag_info(info: TagInfo) -> None:
    """Exibe informações formatadas."""
    print(f"Tag: {info.nome}")
    print(f"Perguntas: {info.quantidade_perguntas}")
    print(f"Link: {info.link}")
    print()


async def scrape_page(page: Page, numero: int) -> list[TagInfo] | None:
    """Processa uma página: navega e extrai as tags."""
    try:
        await navigate_to_tags(page, numero)
        tags = await extract_tags(page)
        # for t in tags:
        #     print_tag_info(t)
        return tags
    except Exception as e:  # noqa: BLE001 - scraper returns None on any page failure
        print(f"[ERRO] página {numero}: {e}")
        return None


def export_tags(data: list[TagInfo], filename: str) -> None:
    df = pd.DataFrame([asdict(t) for t in data])
    df.to_excel(filename, index=False)


async def run_scraper(paginas: int, arquivo: str) -> list[TagInfo]:
    """Orquestra o scraping. Salva o Excel a cada página e para após 2 falhas seguidas."""
    resultados: list[TagInfo] = []
    falhas_seguidas = 0

    async with async_playwright() as p:
        browser = await create_browser(p)
        context = await create_context(browser)
        await apply_stealth(context)

        try:
            page = await context.new_page()
            for numero in range(1, paginas + 1):
                tags = await scrape_page(page, numero)
                if tags:
                    resultados.extend(tags)
                    falhas_seguidas = 0
                    # export_tags(resultados, arquivo)  # salva a cada página
                    # print(f"[OK] página {numero}: {len(resultados)} tags até agora")
                else:
                    falhas_seguidas += 1
                    # if falhas_seguidas >= 2:
                    #     print("[PARADO] 2 falhas seguidas, provavelmente bloqueio.")
                    #     break
        except KeyboardInterrupt:
            print("\n[INTERROMPIDO] salvando o que foi coletado...")
        finally:
            await browser.close()
            # if resultados:
            #     export_tags(resultados, arquivo)

    return resultados


if __name__ == "__main__":
    dados = asyncio.run(run_scraper(paginas=3, arquivo="stackoverflow_tags.xlsx"))
    print(f"\n--- Concluído: {len(dados)} tags salvas ---")
