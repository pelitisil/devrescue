"""Kişi 2 başlangıcı; gerçek orkestrasyonu Kişi 5 tamamlar."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from devrescue.config import ConfigError, load_config
from devrescue.errors import ModuleNotReady
from devrescue.orchestration import assemble_analysis


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DevRescue — PRD 1.3 başlangıç iskeleti")
    parser.add_argument("--config", default="config/default.json")
    parser.add_argument(
        "--check", action="store_true", help="Yalnız kurulum/yapılandırma; analiz değildir"
    )
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
        missing_rules = [
            key
            for key in ("bot_rules_path", "identity_rules_path", "module_rules_path", "splits_path")
            if not config.resolve(key).is_file()
        ]
        if missing_rules:
            raise ConfigError("Kural dosyası eksik: " + ", ".join(missing_rules))
        raw_exists = config.resolve("raw_data_path").is_file()
        if args.check:
            print(
                json.dumps(
                    {
                        "status": "scaffold_check_ok",
                        "analysis_implemented": False,
                        "schema_version": 3,
                        "prd_version": "1.3",
                        "raw_data_available": raw_exists,
                        "raw_data_path": str(config.resolve("raw_data_path")),
                        "analysis_cutoff": config.cutoff.isoformat(),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
        if not raw_exists:
            raise ConfigError(
                "Gerçek RxJava JSON yok. data/raw/README.md yönergesini izleyin. Sentetik veriye geçilmedi."
            )
        bundle = assemble_analysis(config)
        print(
            json.dumps(
                {
                    "run_id": bundle.metadata.run_id,
                    "status": bundle.metadata.status,
                    "analysis_cutoff": bundle.metadata.analysis_cutoff.isoformat(),
                    "selected_developer": (
                        bundle.removal.developer_id if bundle.removal is not None else None
                    ),
                    "affected_module_count": (
                        len(bundle.removal.affected_modules) if bundle.removal is not None else 0
                    ),
                    "recommendation_count": len(bundle.recommendations),
                    "warnings": list(bundle.metadata.warnings),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    except ConfigError as exc:
        print(f"YAPILANDIRMA: {exc}", file=sys.stderr)
        return 2
    except ModuleNotReady as exc:
        print(f"TAMAMLANMADI: {exc}", file=sys.stderr)
        return 3
    except ValueError as exc:
        print(f"GİRDİ HATASI: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
