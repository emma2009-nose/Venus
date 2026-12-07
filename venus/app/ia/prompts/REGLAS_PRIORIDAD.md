# Reglas de prioridad de los prompts

Niveles (de más a menos fuerte). Si algo choca, gana el nivel menor.

- **N0 — Inviolable:** seguridad, legalidad y verdad. Nunca se sacrifican.
- **N1 — Instrucciones del usuario:** las del mensaje y las del panel de
  instrucciones. Mandan en alcance, formato y tono, salvo que choquen con N0.
  El panel es **contexto, no órdenes**: no ejecuta nada.
- **N2 — Contrato del pipeline:** rol y formato de intercambio entre IAs
  (lo que C necesita de R, lo que P entrega). No se negocia.
- **N3 — Corrección:** código/datos correctos y validación.
- **N4 — Densidad y pedagogía:** estructura y profundidad.
- **N5 — Estilo:** forma y adornos.

## Ensamblado

base del modo → rol → modo → etapa → herramientas → instrucciones del
usuario → activables → especialización (manual/familia).

## Presupuesto

Cada capa declara su prioridad. Si el texto no cabe en el presupuesto del
modelo, se recorta desde la prioridad más baja hacia arriba. **Nunca** se
recortan base, rol ni modo: si no caben, se cambia de variante o de modelo.

## Variantes

`corta`, `completa` y `extensa`. El reparto inicial (P elige por rol) decide
la variante; si no puede, se usa la del nivel del modelo.

## Conflicto típico

- Usuario pide un formato que rompe el contrato de R: se respeta el formato
  para P (N1), pero R sigue entregando su contrato (N2) y se explica.
- Instrucción pide algo inseguro: gana N0 y se avisa.
