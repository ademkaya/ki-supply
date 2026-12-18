# -*- coding: utf-8 -*-
"""Web arayüzünde kütüphane işlemleri: pencere programı, CLI ve MCP ile aynı servis çağrıları.
Yazan her işlem önce plan döndürür; yalnız confirm=true (gerçek boole) ile yazar."""
from . import ops, service


def run(cfg, body):
    op = str(body.get("op") or "")
    name = str(body.get("name") or "")
    library = (cfg.get("library") or "").strip()          # her işlem ekranda görünen hedef kütüphaneye
    confirm = body.get("confirm") is True
    text = lambda key: str(body.get(key) or "").strip()   # noqa: E731
    if not library:
        raise service.ServiceError("Kütüphane seçilmemiş.")
    if op == "remove":
        return service.remove_symbol(cfg, name, library, confirm)
    if op == "set":
        return service.update_symbol_field(cfg, name, text("field"), str(body.get("value") or ""), library, confirm)
    if op == "set_many":
        changes = body.get("changes")
        if not isinstance(changes, dict):
            raise service.ServiceError("Değişiklik listesi geçersiz.")
        add, remove = body.get("add") or [], body.get("remove") or []
        if not isinstance(add, list) or not isinstance(remove, list) or not all(isinstance(r, dict) for r in add):
            raise service.ServiceError("Değişiklik listesi geçersiz.")
        return service.update_symbol_fields(cfg, name, changes, library, confirm, add, remove)
    if op == "add_custom":
        return service.add_custom_distributor(cfg, name, text("distributor"), text("number"), text("mpn"), library, confirm)
    if op == "add_dist":
        return service.add_distributor(cfg, name, text("distributor"), text("number") or None, library=library, confirm=confirm)
    if op == "remove_dist":
        return service.remove_distributor(cfg, name, text("distributor"), library, confirm)
    if op == "fill":
        return service.fill_distributors(cfg, name, library=library, confirm=confirm)
    if op == "verify":
        return service.verify_symbol(cfg, name, library)
    if op == "validate":
        return ops.validate_library(cfg, library)
    if op == "backups":
        return ops.restore_library(cfg, library, list_only=True)
    if op == "restore":
        if not text("backup"):
            raise service.ServiceError("Geri yüklenecek yedeği seç.")
        return ops.restore_library(cfg, library, backup=text("backup"), dry_run=not confirm)
    raise service.ServiceError("Bilinmeyen işlem.")
