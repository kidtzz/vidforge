"""Template modul kosong untuk VidForge.
Salin folder ini ke modules/<nama_modul>/ (tanpa underscore di depan) untuk mengaktifkannya.
"""

from __future__ import annotations

from typing import Any

from core.job_queue import Job

NAME = "Nama Modul"
DESCRIPTION = "Deskripsi singkat tentang apa yang dilakukan modul ini."

INPUT_SCHEMA = [
    {
        "name": "example_text",
        "label": "Input Teks",
        "type": "text",
        "required": True,
        "default": "",
        "placeholder": "Masukkan teks...",
    },
]


def run(input_data: dict[str, Any], job: Job) -> dict[str, Any]:
    text = str(input_data.get("example_text") or "").strip()
    job.update(50, "Memproses...")

    # Simpan file hasil di job.output_dir, lalu kembalikan metadata video
    return {
        "videos": [
            # {
            #     "filename": "output.mp4",
            #     "url": f"/outputs/{job.id}/output.mp4",
            #     "title": text,
            #     "caption": text,
            #     "hashtags": "#vidforge",
            # }
        ]
    }
