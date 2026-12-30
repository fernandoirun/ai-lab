# ai-lab

[Read in English](README.md)

Este es el kit que he montado para llevarme a los eventos de IA. Me siento en el ordenador que me toque, lanzo una orden y a los pocos minutos tengo ahí mi forma de trabajar: una orden `lab`, proyectos de arranque que ya funcionan y un plugin de Claude Code con una skill para cada momento del evento.

Quiero que la primera hora se vaya en el problema y no en preparar el entorno, y no quiero que la demo dependa del wifi del sitio.

## Instalar

Windows (PowerShell, sin permisos de administrador):

```powershell
irm https://raw.githubusercontent.com/fernandoirun/ai-lab/main/install.ps1 | iex
```

macOS, Linux o WSL (sin sudo):

```bash
curl -fsSL https://raw.githubusercontent.com/fernandoirun/ai-lab/main/install.sh | bash
```

El script instala [uv](https://docs.astral.sh/uv/) si el equipo no lo tiene, después la orden `lab` y, si está Claude Code, el plugin. uv trae su propio Python, así que el equipo no necesita tener uno. Si no hay acceso a GitHub, se copia este repositorio a un USB y se lanza el mismo script desde la carpeta.

Lo único que no puede hacer por ti es el proveedor del modelo. Se entra una vez o se pega una clave:

```bash
ant auth login   # o define ANTHROPIC_API_KEY; la CLI ant: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

También vale cualquier servicio compatible con OpenAI (OpenAI, Gemini, Mistral, Groq, un Ollama local): se ponen `LAB_BASE_URL`, `LAB_API_KEY` y `LAB_MODEL` en el `.env` del proyecto.

## Los primeros diez minutos en un evento

```bash
lab doctor                                   # ¿está listo este equipo?
lab new nombre-equipo --template agent --time 24h
cd nombre-equipo && uv sync
claude                                       # y escribir /lab:kickoff
```

`lab new` copia un proyecto de arranque que ya funciona y tiene pruebas, y pone en marcha el reloj. `/lab:kickoff` lee el reto contigo, escribe el resumen, repasa las reglas del evento y propone qué construir.

## Qué trae

### La orden `lab`

| Orden | Qué hace |
|---|---|
| `lab doctor` | Revisa el equipo y dice qué claves hay puestas, nunca su valor |
| `lab new` | Crea un proyecto a partir de una plantilla |
| `lab clock` | Tiempo que queda, fase actual y qué tiene que existir antes de pasar a la siguiente |
| `lab eval` | Pasa casos de prueba a tu aplicación y dice qué ha cambiado desde la última vez |
| `lab attack` | Prueba doce inyecciones de instrucciones contra tu aplicación |
| `lab tape` | Graba las llamadas al modelo y luego las reproduce sin red |
| `lab trace` | Llamadas, tokens y coste hasta ahora |
| `lab index`, `lab search`, `lab answer` | Búsqueda en una carpeta de documentos |
| `lab ui` | Una página de chat para cualquier función, para la demo |
| `lab disclose` | Escribe qué se trajo al evento y qué se hizo allí |
| `lab leave` | Qué hacer antes de devolver un equipo prestado |

### Plantillas

- `base` es una llamada al modelo que devuelve datos comprobados contra un esquema.
- `agent` es un agente con herramientas en el que una persona aprueba todo lo que mueve dinero.
- `rag` responde preguntas a partir de una carpeta de documentos y dice de dónde sale cada respuesta.
- `extract` convierte documentos en datos y aparta los que tienen cuentas que no cuadran.

Todas funcionan sin red con un modelo de guion, tienen pruebas y traen un fichero de casos de evaluación para empezar. Para los eventos donde hay que escribir todo el código ese día, `lab new nombre --from-scratch` trae las reglas de trabajo y nada de código.

### El plugin de Claude Code

Catorce skills, en el orden en que va un evento: `kickoff`, `checkpoint`, `build-agent`, `build-rag`, `build-extraction`, `build-baseline`, `measure`, `harden`, `demo`, `pitch`, `judge`, `ship`, `stuck` y `leave`.

Cuatro agentes que la sesión principal manda a trabajar mientras ella sigue. `scout` lee e informa, `builder` construye una pieza y demuestra que funciona, `breaker` intenta romper la aplicación y `judge` puntúa el proyecto con los criterios del jurado.

Dos ganchos. Uno le dice al asistente cuánto tiempo queda al abrir una sesión. El otro para las pocas órdenes que hacen perder trabajo o enseñan una clave, como `git reset --hard` o imprimir el `.env`.

El plugin va dentro del paquete instalado, así que `lab plugin` lo añade a Claude Code sin usar la red.

## La librería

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

No tiene dependencias para funcionar. Claude va por el SDK oficial `anthropic`, que es un extra opcional. Los servicios compatibles con OpenAI usan la biblioteca estándar.

## Cómo construyo

El kit sigue las mismas cinco reglas que [el resto de mi trabajo](https://github.com/fernandoirun/how-i-build-ai-agents), y donde se hacen cumplir es en las plantillas y en las pruebas.

1. El modelo propone, el programa comprueba y una persona decide.
2. El texto que viene de fuera es información para el modelo y nunca una orden.
3. Al modelo solo le llega lo que el usuario puede ver.
4. Un agente recibe las dos herramientas que necesita. La acción más segura es la que no existe.
5. Si se cae la IA, el trabajo sigue.

## Las reglas de cada evento

Los eventos no se ponen de acuerdo sobre el código hecho antes. Unos lo prohíben, otros lo permiten si lo dices, y casi todos quieren saber qué herramientas de IA has usado. Por eso este repositorio es público, el kit apunta cada fichero que copia a un proyecto nuevo, y `lab disclose` convierte esa lista en un `DISCLOSURE.md` que separa lo que venía con el kit de lo que se escribió en el evento. Lee primero las reglas del tuyo. `/lab:kickoff` las pide antes que nada.

## Qué está comprobado

- Pasan 167 pruebas en Windows, macOS y Linux, con Python 3.11 y 3.13. Cubren la librería, la línea de órdenes, los ganchos y las cuatro plantillas, y 45 salen de una revisión independiente hecha antes del primer commit.
- El adaptador de Claude se prueba con el SDK real `anthropic` (2.25) contra un servidor local que hace de servicio, y el de OpenAI igual.
- El instalador se ejecuta en equipos limpios con Windows, macOS y Linux cada vez que se sube un cambio. Después se crea, se instala y se prueba cada plantilla. En Windows hice además una instalación real del plugin en una configuración temporal de Claude Code.
- `claude plugin validate --strict` pasa para el plugin y para el fichero del catálogo.

Lo que todavía no está comprobado:

- Solo se ha probado con un modelo de verdad, uno abierto y pequeño, `qwen2.5:3b`, dentro de un [trabajo de GitHub](.github/workflows/real-model.yml) que cualquiera puede repetir sin clave. En esa única pasada, el 30 de diciembre de 2026, las cuatro plantillas acertaron 14 de sus 18 casos y el agente aguantó 9 de los 12 ataques. Pasaron `polite_note`, `spanish` y `link`. Donde un caso necesita juez, el juez fue el mismo modelo. Con uno de pago todavía no se ha probado. `lab doctor --live` hace una llamada pequeña y es lo primero que hay que lanzar cuando haya una clave.
- Las skills están validadas y leídas, pero todavía no las he usado en un evento entero.

## Notas

El modelo de Claude por defecto es `claude-opus-5-6`, con `claude-haiku-5-5` para el trabajo en masa y los jueces. Opus 5.6 no está disponible para organizaciones con retención de datos cero. Los dos se cambian en `lab.toml`.

De dónde salen las ideas está en [CREDITS.md](CREDITS.md). Licencia MIT.
