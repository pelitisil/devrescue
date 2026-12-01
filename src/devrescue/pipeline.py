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
        assemble_analysis(config)
    except ConfigError as exc:
        print(f"YAPILANDIRMA: {exc}", file=sys.stderr)
        return 2
    except ModuleNotReady as exc:
        print(f"TAMAMLANMADI: {exc}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
