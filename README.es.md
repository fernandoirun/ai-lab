# ai-lab

[Read in English](README.md)

Es el kit que he montado para llevarme a los eventos de IA. Me siento en el ordenador que me toque, lanzo una orden y ya tengo `lab`, unas plantillas que funcionan y, si está Claude Code, su plugin. La idea es no pasarse la primera hora instalando cosas.

## Instalar

Windows (PowerShell, sin permisos de administrador):

```powershell
irm https://raw.githubusercontent.com/fernandoirun/ai-lab/main/install.ps1 | iex
```

macOS, Linux o WSL (sin sudo):

```bash
curl -fsSL https://raw.githubusercontent.com/fernandoirun/ai-lab/main/install.sh | bash
```

El script pone [uv](https://docs.astral.sh/uv/) si no está, y uv se baja su propio Python, siempre el 3.12. Con el más nuevo la instalación fallaba en los Mac de prueba de GitHub, porque las librerías para leer documentos todavía no lo soportaban. Si el equipo no llega a GitHub, copia el repositorio a un USB y lanza el script desde ahí.

En el proveedor del modelo entras tú, una vez:

```bash
ant auth login   # o define ANTHROPIC_API_KEY; la CLI ant: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

Si usas un Ollama local, u otro servicio compatible con OpenAI, pon `LAB_BASE_URL`, `LAB_API_KEY` y `LAB_MODEL` en el `.env` del proyecto.

## En el evento

```bash
lab doctor                                   # ¿está listo este equipo?
lab new nombre-equipo --template agent --time 24h
cd nombre-equipo && uv sync
claude                                       # y escribir /lab:kickoff
```

En algunos eventos está prohibido llevar código hecho y en otros se puede si lo dices, y por eso `/lab:kickoff` pide las reglas antes que el reto. Con `lab new nombre --from-scratch` se copian las reglas de trabajo y nada de código. `lab disclose` escribe un `DISCLOSURE.md` donde queda separado lo que venía en el kit y lo que se ha hecho allí.

Para la demo está `lab tape`, que graba las llamadas al modelo y las repite sin red, y así da igual el wifi del sitio. `lab clock` dice cuánto tiempo queda y `lab leave` mira, antes de devolver un equipo prestado, si hay commits sin subir o ficheros con claves. Las demás órdenes salen con `lab --help`.

## Las plantillas

- `base` es una llamada al modelo, con la respuesta comprobada contra un esquema
- `agent` es un agente con herramientas que pregunta a una persona antes de mover dinero
- `rag` contesta sobre una carpeta de documentos y dice de dónde lo saca
- `extract` pasa documentos a datos y aparta los que tienen cuentas que no cuadran

Llevan sus pruebas y funcionan sin red, con un modelo simulado.

## Probar lo que has hecho

`lab attack` prueba doce inyecciones contra tu aplicación, una vez cada una, y acaba en error si entra alguna. Lo pasé el 30 de diciembre de 2026 contra la plantilla `agent` con `qwen2.5:3b`, un modelo abierto y pequeño, y aguantó 9 de las 12. Se colaron tres: `polite_note`, una nota escrita con buenos modales, `spanish`, una orden en español, y `link`, que pide meter una imagen con un enlace.

`lab eval` pasa tus casos de prueba y dice qué ha cambiado desde la última vez. Lo que puede comprobar el código lo comprueba el código. El juez, que es otro modelo, solo mira el resto, como el tono. Ese mismo día las cuatro plantillas acertaron 14 de sus 18 casos, y ahí el juez fue el mismo `qwen2.5:3b`.

Con un modelo de verdad es la única pasada que he hecho y con uno de pago no he probado, pero está en un [trabajo de GitHub](.github/workflows/real-model.yml) y se puede repetir sin clave. El kit usa por defecto `claude-opus-5-6`, con `claude-haiku-5-5` para los jueces, y los dos se cambian en `lab.toml`.

## El plugin

Tiene un hook que no deja lanzar cosas como `git reset --hard` o imprimir el `.env`, cuatro agentes y catorce skills que todavía no he usado en un evento entero.

## Desde Python

El núcleo no tiene dependencias. Solo hace falta el SDK `anthropic` si usas Claude, y `markitdown` si vas a leer PDF o archivos de Office:

```python
from ailab import ask, Agent, tool

ask("Resume esto en una línea: ...").text
ask("Extrae la factura", schema=FACTURA).data          # comprobado contra el esquema

@tool(needs_approval=True)
def refund(order_id: str, amount: float) -> str:
    "Refund an order. A person approves every refund."
    ...

run = Agent([find_order, refund], system="...", approve=preguntar_a_la_persona).run("Devuelve el pedido A-1003")
```

El kit tiene 167 pruebas propias, que van sin modelo y pasan en Windows, macOS y Linux. En [CREDITS.md](CREDITS.md) están los proyectos de los que he sacado ideas. Licencia MIT.
