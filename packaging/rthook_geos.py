"""PyInstaller başlangıç kancası: shapely (ve numpy) yerine geos_shim. Alt işlemlerde de çalışır."""
import geos_shim

geos_shim.install()
