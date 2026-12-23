# Tipo de disco

- **Qué mide:** si el disco donde está Windows es de estado sólido (SSD) o mecánico (HDD).
- **Cómo lo mide:** lee `Get-CimInstance MSFT_PhysicalDisk`. Un disco NVMe siempre es de estado sólido.
- **Por qué importa:** Windows es bastante más lento en un disco mecánico, aunque no tenga ninguna falla.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida. **Ediciones:** Cliente y Técnico.

| Dato | Estado |
| --- | --- |
| Estado sólido (SSD) | OK |
| Mecánico (HDD) | OK: solo informa |
| Windows no conoce el tipo | Omitida |

## Límites

- En máquinas virtuales, discos en RAID y algunos adaptadores, Windows no conoce el tipo.
- Solo mira el disco de Windows, no los demás.
- No mide la velocidad. La [salud](salud-de-los-discos.md) es otra revisión, del nivel Avanzado.
