import pkgutil
from importlib import import_module

from backend.adapters._base import Adapter

# A leading _ on a module name is dropped, so avature/_avature.py is the ats "avature"
# Will change this to a dictionary if I ever stop adding new adapters, but for the time being this is more convenient


for info in pkgutil.walk_packages(__path__, f"{__name__}."):
    if not info.ispkg:
        import_module(info.name)

ADAPTERS: dict[str, type[Adapter]] = {
    cls.__module__.rsplit(".", 1)[-1].lstrip("_"): cls
    for cls in Adapter.__subclasses__()
}

# Adapters kept in a subfolder, by the folder's name: {"kpmg": "avature", "apple":
# "bespoke"}. The Orgs page uses it to say "this is an Avature site".
FOLDERS: dict[str, str] = {
    key: cls.__module__.split(".")[2]
    for key, cls in ADAPTERS.items()
    if cls.__module__.count(".") > 2
}
