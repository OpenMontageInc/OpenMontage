"""Montage DZ — the Algerian Darja short-form ad studio built on OpenMontage.

Pipeline: product photos + facts → Darja script plans → cloned Darja narration →
rendered vertical videos → measured quality gate → peak-hour schedule →
TikTok publish (or ready-to-post queue).

Public entry points:
    montage_dz.studio.run_product    one product → N complete videos
    montage_dz.studio.run_daily      the scheduled daily run (CI entry point)
    montage_dz.cli.main              the CLI (`python -m montage_dz`)
"""

__version__ = "0.1.0"

__all__ = ["__version__"]
