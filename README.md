# PathAtlas

PathAtlas es una herramienta para Linux de línea de comandos para recorrer directorios y
normalizar los nombres de archivos y carpetas. Permite trabajar sobre una ruta
específica indicada mediante el subcomando obligatorio `path`. Por defecto muestra
una vista previa; los renombrados solo se aplican al añadir `--run`.

El proyecto también incluye funciones de Python para guardar árboles de
directorios en JSON. Estas funciones se
invocan desde código; la CLI se encarga del renombrado.

## Características Principales

*   **Normalización y renombrado:**
    *   Aplica la convención elegida para archivos y carpetas, elimina tildes y conserva signos compatibles como `+`, `#`, `%` y paréntesis. Las extensiones se normalizan a minúsculas.
    *   Elimina prefijos numéricos iniciales en nombres de carpetas y separa las palabras de nombres como `miArchivo` o `HTTPServer`.
    *   Gestión automática de colisiones agregando `uuid4().hex` entre paréntesis para evitar sobrescribir archivos existentes.
    *   Procesa primero los archivos y después las carpetas, de mayor a menor profundidad y con orden alfabético dentro de cada nivel.
    *   Omite enlaces simbólicos y carpetas excluidas; omite y registra cualquier cambio que acorte el nombre.
*   **Configuración y vista previa:**
    *   Carga y valida `config.toml` una vez por ejecución.
    *   Muestra los cambios agrupados por carpeta y permite revisarlos antes de usar `--run`.
*   **Funciones disponibles desde Python:**
    *   Construye árboles con diccionarios para directorios y `null` para archivos al serializarlos a JSON.
    *   Guarda las estructuras en un archivo JSON separado de la configuración.

### Configuración Avanzada

La CLI lee `config.toml` desde el directorio de trabajo actual, también al usar
el subcomando `path`. Ejecuta los comandos desde la raíz del repositorio.
Ejemplo de configuración:

```toml
# Estas carpetas conservan su nombre y no se recorre su contenido.
ignore = [".git", "__pycache__", "node_modules", "build", "dist"]

[naming]
files = "kebab-case"
directories = "kebab-case"
```

*   `ignore`: Lista de nombres exactos de carpetas que se omiten junto con todo su contenido. La comparación distingue mayúsculas y minúsculas; no admite patrones ni rutas completas.
*   `naming.files` y `naming.directories`: Convención aplicada a cada tipo de entrada. Ambas usan `kebab-case` si se omiten.

| Convención | Resultado para `Mi Archivo.TXT` |
| :--- | :--- |
| `kebab-case` | `mi-archivo.txt` |
| `snake_case` | `mi_archivo.txt` |
| `camelCase` | `miArchivo.txt` |
| `CamelCase` o `PascalCase` | `MiArchivo.txt` |
| `SCREAMING_SNAKE_CASE` | `MI_ARCHIVO.txt` |

TOML admite comentarios con `#`. Las claves adicionales se ignoran. Para migrar
una configuración anterior, traslada `mount_point_label` e `ignore` de
`config.json` a `config.toml` con la sintaxis anterior; la CLI ya no lee JSON
como configuración. La etiqueta heredada no se utiliza; basta con conservar `ignore` y `naming`.

Las entradas ocultas, cuyo nombre empieza por `.`, se omiten automáticamente.
Añade `venv` u otras carpetas visibles a `ignore` si deben quedar excluidas.

## Arquitectura y Entorno

*   **Linux**, **Python >= 3.13** y **`uv`** para gestionar el entorno y las dependencias.
*   **Dependencias de ejecución:** `tomlkit>=0.15.3`, para leer configuración TOML.
*   **Desarrollo y pruebas:** el grupo `dev` incluye `pytest` y `pytest-mock`.
*   **Biblioteca estándar:** `pathlib`, `json`, `unicodedata` y `logging`, entre otros módulos. Las dependencias se fijan en `uv.lock`.

## Instalación y Uso

1.  **Requisitos:**
    *   Tener instalado Python 3.13 o superior.
    *   Tener instalado `uv` en el sistema.

2.  **Instalar dependencias:**
    Clona el repositorio y, dentro del directorio raíz, ejecuta:
    ```bash
    uv sync
    ```

3.  **Configurar y revisar los renombrados:**
    Ajusta `config.toml` y ejecuta una vista previa sobre una carpeta:
    ```bash
    uv run main.py path "/ruta/Mis Archivos"
    ```

4.  **Aplicar los renombrados revisados:**
    ```bash
    uv run main.py path "/ruta/Mis Archivos" --run
    ```

Comprueba la ruta seleccionada y las exclusiones antes de aplicar cambios.
La ejecución vuelve a escanear y calcular los destinos; la vista previa no
guarda un plan en disco. No se modifica el contenido de los archivos.

Se muestra la cantidad de archivos y directorios pendientes de renombrar al
inicio y se repiten los recorridos al finalizar para mostrar cuántos quedan.
Estos conteos respetan las exclusiones y omiten los nombres ya normalizados.
En la vista previa, el conteo final refleja los nombres sin modificar.

También se muestran los totales de archivos y directorios antes y después
de la normalización, incluidos los nombres ya normalizados. Se cuentan las
entradas visibles dentro del ámbito del recorrido: se omiten directorios
ignorados y su contenido, entradas ocultas y enlaces simbólicos, y no se
cuenta el directorio raíz. Se indica si ambos totales coinciden y se emite
una advertencia si cambian. Esta comparación verifica cantidades; no
comprueba el contenido de los documentos.

Para consultar las opciones de la CLI:

```bash
uv run main.py --help
uv run main.py path --help
```

## Organización por responsabilidad

| Módulo | Responsabilidad |
| :--- | :--- |
| `main.py` | Argumentos de la CLI, logging y coordinación del renombrado. |
| `core/config_loader.py` | Carga única y validación de la configuración TOML. |
| `core/traversal.py` | Recorrido recursivo, exclusiones, selección de nombres y construcción del árbol. |
| `core/actions.py` | Orden de renombrado, resolución de colisiones y ejecución o vista previa. |
| `core/scanner.py` | Coordinación del escaneo de estructuras. |
| `core/structure_storage.py` | Lectura y guardado de estructuras en JSON. |
| `utils/text_utils.py` | Normalización de nombres. |

Las pruebas se agrupan por módulo en `tests/`. El renombrado procesa primero los
archivos y después las carpetas, de mayor a menor profundidad. La vista previa
es el modo predeterminado; `uv run main.py path "/ruta" --run` aplica los cambios.

Ejecuta toda la suite con `uv run pytest`.

### Salida de la CLI

La salida muestra la ruta de la carpeta una vez por grupo y después los pares
de nombres, tanto en vista previa como al aplicar los cambios:

```text
/ruta/Mis Archivos
Foto Verano.JPG -> foto-verano.jpg
Mi Informe.TXT -> mi-informe.txt
```

Los avisos y errores incluyen su nivel (`WARNING` o `ERROR`). La aplicación de
los cambios depende de `--run`; el formato de los pares es el mismo en ambos
modos.

### Trabajar sobre una ruta específica

El subcomando `path` permite indicar un directorio sin depender de la detección
de la unidad. Acepta rutas absolutas, relativas y `~`; la ruta debe existir y ser un
directorio. Las exclusiones de `config.toml` también se aplican a este modo.

```bash
# Vista previa
uv run main.py path "/ruta/Mis Archivos"

# Aplicar los renombrados
uv run main.py path "/ruta/Mis Archivos" --run
```

Se procesan los archivos y subdirectorios dentro de la ruta indicada; el
directorio raíz conserva su nombre. El subcomando `path` es obligatorio; no se detectan unidades automáticamente.

### Normalización y validación de renombrados

La limpieza elimina tildes y convierte espacios, guiones bajos, guiones,
comillas, puntos, comas, el punto medio `·` y los signos `*?!¡¿` en separadores.
También separa límites de mayúsculas como `miArchivo` o `HTTPServer` antes de
aplicar la convención elegida. Conserva símbolos como `+`, `#`, `%`, `&` y
paréntesis. Los caracteres `<>:"/\\|` y los de control se sustituyen por
separadores. Los prefijos numéricos separados del título se eliminan solo de
los directorios; `2024Fotos` conserva el año.

Ejemplos con `kebab-case`:

- `Programación en C++ y C#.TXT` → `programacion-en-c++-y-c#.txt`.
- `Copy of Informe.TXT` → `copy-of-informe.txt`.
- `Aportación.PDF` → `aportacion.pdf` (también con tilde descompuesta en Unicode).
- `r5-·-Cuadro de Aportación.PDF` → `r5-cuadro-de-aportacion.pdf`.
- Carpeta `01. Mis Documentos` → `mis-documentos`.
- `A!.TXT` y `A?.TXT` → `a.txt`.
- `MiArchivo.TXT` → `mi-archivo.txt`.
- Un UUID de colisión se conserva en ejecuciones posteriores, incluso con `SCREAMING_SNAKE_CASE`.

Antes de modificar el lote se validan todos los nombres y se reservan los
destinos para archivos y directorios. La vista previa y la ejecución usan
ese mismo procedimiento. Cada ejecución genera nuevos UUID para las colisiones;
los destinos de dos ejecuciones independientes pueden tener sufijos distintos.
Los nombres vacíos o inválidos se registran como errores y se
omiten, continuando con los demás elementos. Los enlaces simbólicos se
omiten como origen y cuentan como destinos ocupados, incluso si están rotos.

### Pérdida de caracteres

Tanto la vista previa como `--run` omiten los cambios que acorten el nombre
limpio y continúan con el lote. El aviso indica el origen, el destino y
cuántos caracteres se perderían. El cálculo incluye la extensión y se hace
antes de añadir el UUID de colisión. Por ejemplo, `Informe!.TXT` conserva su
nombre porque `informe.txt` pierde un carácter. `Programación.TXT` sí puede
pasar a `programacion.txt` porque ambos nombres tienen la misma longitud.

### Carga de configuración

`main()` carga y valida `config.toml` una sola vez mediante `load_config()`.
Las consultas de `ignore`, `mount_point_label` y `naming` usan el resultado en
memoria; los recorridos reciben las exclusiones y la convención directamente,
sin volver a abrir el TOML.
Cambiar el archivo durante el proceso no modifica la configuración de ese lote.
Cada nueva ejecución vuelve a cargar el archivo, sin estado global compartido.

El archivo se lee con `tomlkit`. `ignore` debe ser
una lista de strings y `mount_point_label`, si se proporciona, un string no
vacío. `[naming]` debe ser una tabla y sus convenciones deben pertenecer a las
opciones documentadas. Si falta `ignore`, se usa una lista vacía. La clave heredada `mount_point_label` se acepta por compatibilidad, pero no se utiliza. Si el archivo
falta, no puede leerse o es inválido, la CLI registra el error y termina
con código 2 antes de escanear o renombrar.

### Generar una estructura JSON desde Python

La CLI no exporta estructuras automáticamente. Para crear una instantánea,
carga las exclusiones y llama al escáner con una ruta de salida explícita:

```python
from pathlib import Path
from core.config_loader import load_config
from core.scanner import scanner_structure_directories

config = load_config(Path("config.toml"))
scanner_structure_directories(
    Path("/ruta"), config["ignore"], Path("structure.json")
)
```

El JSON usa el nombre normalizado del directorio raíz como clave y conserva
los nombres originales de sus elementos. Los directorios se representan con
objetos y los archivos con `null`; se omiten enlaces simbólicos y elementos
cuyo nombre esté en `ignore`. Este escaneo no renombra archivos ni carpetas.

Si el archivo de salida ya contiene un objeto JSON válido, se actualizan sus claves
de primer nivel con la estructura nueva. Una raíz con la misma clave se
reemplaza; las otras se conservan. Si el JSON existente está mal formado,
el guardado termina sin sobrescribirlo. Sin `structure_path`, el escáner
recorre el árbol pero no escribe una instantánea. Las escrituras de PathAtlas
se coordinan mediante `fcntl.flock` sobre el directorio para conservar las raíces de actualizaciones concurrentes.

## Recorrido y seguridad en Linux

La CLI recoge archivos y directorios en un recorrido inicial y repite el
escaneo después del lote para verificar conteos. Los selectores de archivos y
directorios comparten el mismo recorrido y reglas de exclusión.

Los nombres preparados se transportan desde el escaneo hasta la planificación.
La reutilización distingue ruta, tipo de entrada y convención. Si el tipo
cambia, se vuelve a calcular el nombre; se mantienen las comprobaciones del
origen, los enlaces simbólicos, los destinos ocupados y las reservas del lote.
La lista de descartes conserva las rutas originales.

Los renombrados utilizan exclusivamente `renameat2(RENAME_NOREPLACE)`.
Si la biblioteca del sistema, el kernel o el sistema de archivos no admiten
la operación, el cambio falla sin recurrir a un renombrado que pueda sobrescribir.
Esto protege el destino; no elimina todas las carreras posibles sobre el origen.
La CLI rechaza plataformas distintas de Linux.

Las reglas de normalización son una política de nombres, no una lista de
caracteres prohibidos por Linux. Se conserva el comportamiento previo:
`MiArchivo.TXT` → `mi-archivo.txt`; `Informe!.TXT` se descarta por pérdida
de caracteres. Se conserva también el tratamiento de cambios de mayúsculas
para sistemas de archivos que no las distinguen.

## Experimentos históricos

Los scripts de `experiments/` y sus resultados JSON se conservan como referencia.
Las mediciones registradas corresponden a versiones anteriores; no describen
el rendimiento de la implementación actual. Los prototipos pueden ejecutarse
sobre árboles temporales, pero sus modos no representan necesariamente la CLI.

### Rutas descartadas por pérdida de caracteres

`rename_files_and_directories(...)` devuelve una lista de `Path` con los archivos
y directorios descartados por pérdida de caracteres, tanto en vista previa como
al ejecutar. Son las rutas originales al planificar, no rutas actualizadas tras
renombrar sus padres. No se persisten ni se reprocesan automáticamente.
