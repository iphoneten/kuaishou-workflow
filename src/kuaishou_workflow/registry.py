"""Fixed reviewed theme pairs. User tokens are never Python import paths."""
import importlib

APPROVED_VISUALS = {
    "explain_visuals": "down_jacket",
    "logistics_visuals": "logistics",
    "enso_visuals": "enso_winter",
    "sky_visuals": "sky_colors",
    "straw_visuals": "straw_refraction",
}
_PACKAGE_MODULES = {
    ("explain_visuals", "down_jacket"): "kuaishou_workflow.visuals.down_jacket",
    ("logistics_visuals", "logistics"): "kuaishou_workflow.visuals.logistics",
    ("enso_visuals", "enso_winter"): "kuaishou_workflow.visuals.enso_winter",
    ("sky_visuals", "sky_colors"): "kuaishou_workflow.visuals.sky_colors",
    ("straw_visuals", "straw_refraction"): "kuaishou_workflow.visuals.straw_refraction",
}


def load_visuals(module_name, theme):
    """Load only one of the fixed in-package reviewed art modules."""
    if not isinstance(module_name, str) or not isinstance(theme, str):
        raise ValueError("主题与已审核专属画面模块不匹配；模块名和主题必须是原始字符串")
    target = _PACKAGE_MODULES.get((module_name, theme))
    if target is None:
        raise ValueError("主题与已审核专属画面模块不匹配；不能复用其他题材或任意 import")
    return importlib.import_module(target)
