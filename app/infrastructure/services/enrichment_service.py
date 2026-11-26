import asyncio
import logging
import re

import aiohttp

from app.domain.entities.job import CompanyInfo, Course, Job
from app.infrastructure.scrapers import StackOverflow, glassdoor, udemy_scraper, youtube

logger = logging.getLogger(__name__)


class DataEnrichmentService:
    def __init__(self):
        # Headers padronizados e mais simples (Salario.com.br não exige evasão pesada)
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
        }
        self._tech_dictionary: list[str] | None = None
        self._tech_dictionary_lock = asyncio.Lock()

    async def validate_tags(self, title: str, description: str) -> list[str]:
        """Extrai as tecnologias essenciais mencionadas no cargo."""
        if self._tech_dictionary is None:
            async with self._tech_dictionary_lock:
                if self._tech_dictionary is None:
                    tags = await StackOverflow.run_scraper(2, None)
                    self._tech_dictionary = [tag.nome for tag in tags]

        text = f"{title} {description}".lower()
        ranked = [
            (
                tag,
                len(
                    re.findall(
                        rf"(?<!\w){re.escape(tag)}(?!\w)",
                        text,
                        flags=re.IGNORECASE,
                    )
                ),
            )
            for tag in self._tech_dictionary
        ]
        matched = [
            tag
            for tag, count in sorted(ranked, key=lambda item: item[1], reverse=True)
            if count
        ]
        return matched if matched else ["desenvolvimento", "tecnologia"]

    async def _get_company(self, company_name: str) -> CompanyInfo:
        """Extrai as informações sobre a empresa"""
        company_info = await glassdoor.run_scraper([company_name])
        company_info = company_info.get(
            company_name, CompanyInfo("", 0.0, 0, 0, "", "")
        )
        return company_info

    async def _get_youtube_courses(self, tag: str, limit: int) -> list[Course]:
        """Busca vídeos reais via YouTube"""
        try:
            courses_scraped = await asyncio.to_thread(youtube.buscar_youtube, tag, limit)
        except Exception as e:  # noqa: BLE001 - enrichment is best-effort
            logger.warning("Falha ao buscar cursos no YouTube para %r: %s", tag, e)
            return []

        courses = []

        for course in courses_scraped:
            courses.append(
                Course(
                    title=course.get("titulo", ""),
                    url=course.get("url", ""),
                    platform="YouTube",
                    provider_or_channel=course.get("autor", ""),
                    is_paid=False,
                )
            )

        return courses

    async def _get_udemy_courses(self, tag: str) -> list[Course]:
        """Busca cursos via Udemy Scraper."""
        async with aiohttp.ClientSession() as session:
            scraper = udemy_scraper.UdemyScraper()
            return await scraper.get_courses(tag, session)

        return []

    async def get_courses_for_tag(self, tag: str) -> list[Course]:
        """Orquestra as buscas nos scrapes de cursos."""
        yt_courses, udemy_courses = await asyncio.gather(
            self._get_udemy_courses(f"curso {tag}"),
            self._get_youtube_courses(f"curso {tag}", 1)
        )

        return yt_courses + udemy_courses

    async def enrich(self, job: Job) -> Job:
        # 1. Extração de tags técnicas
        job.technical_requirements = await self.validate_tags(
            job.title, job.description
        )

        # # 2. Associação dos cursos via APIs (YouTube e Udemy)
        courses = []
        for tag in job.technical_requirements[
            :2
        ]:  # Limita a 2 tags para não gerar muito tráfego/custo
            courses.extend(await self.get_courses_for_tag(tag))

        # 3. Associação as informações da empresa
        job.company = await self._get_company(job.company_name)

        job.courses = courses

        return job
