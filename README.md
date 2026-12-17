# PathAtlas

PathAtlas recorre el directorio que indiques con `path` y normaliza los nombres
de sus archivos y carpetas. Por defecto muestra una vista previa. Añade
`--run` para aplicar los cambios.

Desde Python también puedes guardar árboles de directorios en JSON.

## Licencia y código de terceros

PathAtlas se distribuye bajo [licencia MIT](LICENSE). El módulo `validation`
contiene código adaptado de [pathvalidate](https://github.com/thombashi/pathvalidate),
de Tsuyoshi Hombashi, también bajo licencia MIT. Su procedencia y adaptaciones
se documentan en [validation/README.md](validation/README.md), y su aviso de
copyright y licencia original se conservan en [validation/LICENSE](validation/LICENSE).

## Características Principales

*   **Normalización y renombrado:**
    *   Convierte nombres y extensiones a minúsculas, elimina tildes, unifica espacios y guiones bajos como guiones y conserva signos compatibles como `+`, `#`, `!`, `%` y paréntesis.
    *   Conserva todas las palabras, la numeración inicial y los ceros a la izquierda en archivos y carpetas.
    *   Gestión automática de colisiones: prueba sufijos numéricos desde `nombre(1).txt` hasta `nombre(50).txt` y después tokens aleatorios como `nombre(a1b2c3d4).txt` para evitar sobrescribir archivos existentes.
    *   Procesa primero los archivos y después las carpetas, de mayor a menor profundidad y con orden alfabético dentro de cada nivel.
    *   Omite enlaces simbólicos y carpetas excluidas; solicita confirmación al aplicar un cambio que reduzca el nombre en más de cuatro caracteres.
*   **Configuración y vista previa:**
    *   Carga y valida `config.json` una vez por ejecución.
    *   Muestra los cambios agrupados por carpeta y permite revisarlos antes de usar `--run`.
*   **Funciones disponibles desde Python:**
    *   Construye árboles con diccionarios para directorios y `null` para archivos al serializarlos a JSON.
    *   Guarda las estructuras en un archivo JSON separado de la configuración.

### Configuración Avanzada

La CLI lee `config.json` desde el directorio de trabajo actual. Ejecuta los
comandos desde la raíz del repositorio. El archivo incluye estas exclusiones.

```json
{
    "ignore": [
        ".git",
        "__pycache__",
        "node_modules",
        "build",
        "dist"
    ]
}
```

La lista `ignore` contiene nombres exactos de carpetas que se omiten junto
con todo su contenido durante el renombrado. La comparación distingue
mayúsculas y minúsculas. Los patrones y las rutas completas no se interpretan.
Añade, por ejemplo, `venv` si hay un entorno virtual con ese nombre dentro de
la ruta que vas a procesar. El renombrado omite los nombres que empiezan por
punto. El cargador ignora las claves adicionales, como `_comment_ignore`.

## Arquitectura y Entorno

*   **Python >= 3.13** y **`uv`** para gestionar el entorno y las dependencias.
*   Las dependencias declaradas en `pyproject.toml` se fijan en `uv.lock`.
*   **Desarrollo y pruebas:** el grupo `dev` incluye `pytest` y `pytest-mock`.
*   **Biblioteca estándar:** `pathlib`, `json`, `unicodedata` y `logging`, entre otros módulos.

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
    Ajusta `config.json` y ejecuta una vista previa sobre una carpeta:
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
| `configurations/__init__.py` | API interna que expone `Config` y `load_config`. |
| `configurations/manager.py` | Lectura de la configuración JSON. |
| `configurations/validator.py` | Esquema y validación de las exclusiones. |
| `core/traversal.py` | Recorrido recursivo, exclusiones, selección de nombres y construcción del árbol. |
| `core/actions.py` | Orden de renombrado, resolución de colisiones y ejecución o vista previa. |
| `core/scanner.py` | Coordinación del escaneo de estructuras. |
| `core/structure_storage.py` | Lectura y guardado de estructuras en JSON. |
| `utils/text_utils.py` | Normalización de nombres. |

Las pruebas se agrupan por módulo en `tests/`. El renombrado procesa primero los
archivos y después las carpetas, de mayor a menor profundidad. La vista previa
es el modo predeterminado. Añade `--run` para aplicar los cambios.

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

El subcomando `path` requiere un directorio existente. Acepta rutas absolutas,
relativas y `~`. El directorio raíz conserva su nombre. Si se omite el
subcomando o se pasa una ruta vacía o inválida, la CLI termina con código 2
antes de leer la configuración o recorrer archivos. `--run` se puede colocar
antes de `path` o después de la ruta.

### Normalización y validación de renombrados

La limpieza conserva símbolos y puntuación como `+`, `#`, `!`, `%`, `&`,
paréntesis y puntos. En Linux también conserva `?` y `*`; en otros sistemas
los sustituye por separadores. Los caracteres `<>:"/\\|` y los de control
se sustituyen por separadores. La limpieza convierte las letras a minúsculas,
quita las tildes y conserva las palabras, incluida la expresión `Copy of`.
Los números y sus ceros iniciales se mantienen tanto en archivos como en carpetas.

Cada secuencia de espacios, guiones bajos, puntos medios y guiones se reduce
a un guion. Se quitan los guiones iniciales y todas las combinaciones de puntos
y guiones finales. En archivos se aplica también este recorte al final del
nombre base, antes de la última extensión. Repetir la normalización de un
nombre ya limpio produce el mismo resultado.

Ejemplos:

- `Programación en C++ y C#.TXT` → `programacion-en-c++-y-c#.txt`.
- `Copy of Informe.TXT` → `copy-of-informe.txt`.
- `Photocopy Office.PDF` → `photocopy-office.pdf`.
- `Aportación.PDF` → `aportacion.pdf` (también con tilde descompuesta en Unicode).
- `r5-·-Cuadro de Aportación.PDF` → `r5-cuadro-de-aportacion.pdf`.
- Carpeta `01. Mis Documentos` → `01.-mis-documentos`.
- Carpeta `01_Informe` → `01-informe`.
- `Versión 01.02.03.TAR.GZ` → `version-01.02.03.tar.gz`.
- En Linux, `A!.TXT` → `a!.txt` y `A?.TXT` → `a?.txt`.
- Los sufijos de colisión como `archivo(1).txt` y `archivo(a1b2c3d4).txt` se conservan en ejecuciones posteriores.

Antes de modificar el lote se validan todos los nombres y se reservan los
destinos para archivos y directorios. La vista previa y la ejecución usan
ese mismo procedimiento. Primero se usa `itertools.count(1)` para probar
los sufijos `(1)` a `(50)`, en ese orden. Si los 50 están ocupados, se pasa a
`secrets.token_hex(4)` entre paréntesis, con ocho caracteres hexadecimales y
un máximo de 100 intentos adicionales. No se prueba el sufijo numérico `(51)`.
Se comprueba cada candidato en disco y entre los destinos reservados. Si se
agotan los intentos, se registra el error y se omite el elemento.
Los tokens pueden variar entre una vista previa y una ejecución posterior;
dentro de una ejecución se respetan los destinos del plan validado.
Los nombres vacíos o inválidos se registran como errores y se
omiten, continuando con los demás elementos. Los enlaces simbólicos se
omiten como origen y cuentan como destinos ocupados, incluso si están rotos.

El sufijo numérico añade entre 3 y 4 bytes; el hexadecimal añade 10 bytes.
Por ahora no se recorta el nombre para
ajustarlo al límite del sistema de archivos; una colisión cerca de ese límite
puede producir `ENAMETOOLONG`, incluso con caracteres Unicode de varios bytes.
Para corregirlo se debe reservar el espacio del sufijo y la extensión, y
recortar solo el nombre base según su tamaño codificado, sin partir caracteres
Unicode. También habrá que incluir ese recorte en el aviso de pérdida de caracteres.

### Confirmación por pérdida de caracteres

Si la limpieza reduce el nombre en más de 4 caracteres, se muestran el nombre
original, el destino, el nombre limpio, las longitudes y el porcentaje de
reducción. Por ejemplo, `________Informe.TXT` → `informe.txt` pierde 8 de
19 caracteres (42.1%). El cálculo incluye la extensión y excluye los sufijos
añadidos por colisiones, para que estos no oculten la pérdida.

En la vista previa solo se muestra el aviso. Con `--run`, cada renombrado
que supere el umbral requiere responder `s` o `sí` (también acepta `y` o
`yes`). Una respuesta vacía, negativa o una entrada no disponible omite ese
renombrado y continúa con el lote. Los renombrados de los demás elementos,
incluidos los de carpetas contenedoras, siguen su curso.

Esta medida expresa reducción de longitud; no evalúa el significado de lo
eliminado ni cuenta como pérdida los cambios de mayúsculas o tildes que
mantienen la longitud.

### Carga de configuración

`main()` usa `configurations.load_config()` para cargar y validar `config.json`
una sola vez por ejecución. Los recorridos reciben las exclusiones en memoria.
Cada nueva ejecución vuelve a leer el archivo.

El JSON debe ser un objeto. Si incluye `ignore`, su valor debe ser una lista
de cadenas. Si se omite la clave, se usa una lista vacía. Si el archivo falta,
no puede leerse o es inválido, la CLI registra el error y termina con código 2
antes de escanear o renombrar.

### Generar una estructura JSON desde Python

La CLI no exporta estructuras automáticamente. Para crear una instantánea,
carga las exclusiones y llama al escáner con una ruta de salida explícita:

```python
from pathlib import Path
from configurations import load_config
from core.scanner import scanner_structure_directories

config = load_config(Path("config.json"))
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
recorre el árbol pero no escribe una instantánea.

## Experimentos de rendimiento

Los siguientes prototipos y resultados locales se conservan como referencia;
no están integrados en el flujo de renombrado de la CLI.

### Experimento: nombres en lotes de 50 con hilos

`experiments/batch_names.py` compara el flujo actual con un prototipo que
normaliza lotes de 50 nombres de forma secuencial o con 2, 4 y 8 hilos.
La CLI sigue usando el flujo actual. El GIL ya está activo en el intérprete
medido; no es una función que se añada al renombrador.

Para reproducir las mediciones sin tocar unidades reales:

```bash
.venv/bin/python -m experiments.batch_names --names 10000 --files 1000 --repeats 5
.venv/bin/python -m pytest tests/test_batch_experiment.py
```

Resultados locales con Python 3.13.12, GIL activo y 12 CPU lógicas, usando
medianas de cinco repeticiones. Los datos completos están en
[`experiments/batch_names_results.json`](experiments/batch_names_results.json).

| Variante | Normalizar 10 000 nombres | Escanear y renombrar 1000 archivos |
| :--- | ---: | ---: |
| Actual | 101.4 ms | 72.4 ms |
| Lotes de 50, secuencial con caché | 101.6 ms | 72.2 ms |
| Lotes de 50, 2 hilos con caché | 113.3 ms | 72.7 ms |
| Lotes de 50, 4 hilos con caché | 113.0 ms | 70.6 ms |
| Lotes de 50, 8 hilos con caché | 125.8 ms | 73.9 ms |

Todos los modos produjeron los mismos destinos y contenidos. Las pruebas
también cubren lotes vacíos e incompletos, colisiones entre lotes, exclusiones,
carpetas anidadas, vista previa, enlaces simbólicos y confirmaciones en el hilo
principal. Las reservas de destinos y los renombrados se mantienen secuenciales;
se paraleliza únicamente el cálculo de nombres.

La normalización aislada fue entre un 11% y un 24% más lenta con hilos. Las
diferencias del flujo completo son pequeñas y se solapan entre repeticiones;
no demuestran una mejora consistente. Las variantes por lotes reutilizan los
nombres mediante una caché, por lo que cualquier diferencia con el flujo
actual incluye ese cambio; la variante secuencial con caché permite compararlo.

El tiempo incluye escaneo, normalización, creación del pool, planificación y
renombrado. Excluye creación y borrado de datos, salida de logging y espera
humana de confirmaciones. Los archivos son pequeños, temporales y locales:
estas cifras no representan el rendimiento de un SSD externo ni de una unidad
de red. Los lotes agrupan el trabajo, pero el prototipo sigue guardando el plan
completo en memoria.

### Experimento: reutilizar el trabajo de obtención de rutas

`experiments/acquisition_reuse.py` compara el flujo actual con dos prototipos:
reutilizar los nombres calculados durante los dos recorridos existentes y,
además, obtener archivos y directorios en un único recorrido. La CLI conserva
su implementación actual. El experimento solo modifica árboles temporales.

Se encontraron estas repeticiones:

| Trabajo | Flujo actual | Recomendación |
| :--- | :--- | :--- |
| Enumeración del árbol | Una vez para archivos y otra para directorios | Unificar la obtención, manteniendo listas separadas para ordenar |
| Limpieza de cada nombre seleccionado | Obtención, planificación y aviso de pérdida | Calcular en la obtención y transportar el nombre limpio |
| Tipo del origen y enlaces simbólicos | Obtención y acciones posteriores | Conservar comprobaciones actuales: el origen puede cambiar |
| Disponibilidad del destino | Planificación y ejecución | Conservar ambas; un destino puede ocuparse después del plan |
| Reservas de destinos | Planificación global | Mantener después de ordenar, compartidas entre archivos y directorios |
| Confirmación de pérdida de caracteres | Antes de ejecutar cada cambio | Reutilizar el nombre limpio sin sufijo de colisión; mantener la confirmación |

La caché del prototipo distingue `(ruta, es_directorio)`. Por ejemplo,
`Informe _.TXT` se convierte en `informe-.txt` como directorio y en
`informe.txt` como archivo. Si cambia el tipo, hay que volver a calcular
el nombre. Tampoco conviene resolver
colisiones durante el recorrido: cambiaría el orden de asignación de sufijos.
Se mantienen archivos primero y directorios de mayor a menor profundidad.

Los dos benchmarks reproducen la misma secuencia de tokens entre variantes
para comparar destinos y contenidos. Cada intento sigue llamando al generador
real, por lo que su coste está incluido; el envoltorio de comparación también
añade trabajo a todas las variantes.

Para reproducir:

```bash
.venv/bin/python -m experiments.acquisition_reuse --files 1000 --repeats 7
.venv/bin/python -m experiments.acquisition_reuse --files 5000 --repeats 5
.venv/bin/python -m pytest tests/test_acquisition_reuse.py
```

Resultados locales, Python 3.13.12, medianas de siete repeticiones para 1000
archivos, más casos auxiliares. Las variantes se alternan en orden aleatorio;
las dos escalas se miden por separado para evitar competencia entre benchmarks.

| Variante | Vista previa | Escaneo y renombrado |
| :--- | ---: | ---: |
| Actual | 61.86 ms | 75.41 ms |
| Reutilizar nombres, dos recorridos | 53.75 ms | 66.01 ms |
| Reutilizar nombres, un recorrido | 48.16 ms | 58.84 ms |

El último prototipo reduce el tiempo mediano un 22.2% en vista previa y un
22.0% al renombrar. La instrumentación, ejecutada fuera de las mediciones,
registra 3006 → 1003 llamadas de limpieza de archivos y 26 → 13 llamadas a
`iterdir`. Son llamadas de Python, no un conteo de operaciones físicas del disco.
Los datos y muestras están en
[`experiments/acquisition_reuse_results.json`](experiments/acquisition_reuse_results.json).

Las 29 pruebas del nuevo experimento comparan destinos, contenidos y mensajes;
cubren colisiones, exclusiones, nombres inválidos, enlaces rotos, carpetas
anidadas, vista previa y confirmaciones aceptadas/rechazadas. También simulan
orígenes eliminados, convertidos en enlaces o cambiados de tipo después de la
obtención, destinos ocupados después del escaneo y después de planificar, y
orígenes convertidos en enlaces durante la confirmación.

La recomendación es transportar datos preparados desde la obtención hasta el
plan, incluyendo ruta, tipo observado y nombre limpio, y conservar las
validaciones del estado del disco en planificación y ejecución. La caché usa
memoria adicional proporcional a los nombres registrados. Los tiempos incluyen
obtención, ordenación, planificación y ejecución; excluyen creación y borrado
del árbol, instrumentación, salida de logging y espera humana. Los archivos
son pequeños y locales: estas cifras no estiman el rendimiento de una unidad
externa o de red ni garantizan protección atómica contra cambios concurrentes
entre la última comprobación y `rename`.

Con 5000 archivos y cinco repeticiones se obtuvieron estas medianas:

| Variante | Vista previa | Escaneo y renombrado |
| :--- | ---: | ---: |
| Actual | 325.63 ms | 385.05 ms |
| Reutilizar nombres, dos recorridos | 276.00 ms | 344.90 ms |
| Reutilizar nombres, un recorrido | 249.24 ms | 308.19 ms |

La reducción del último prototipo fue del 23.5% en vista previa y del 20.0%
al renombrar, con los mismos resultados finales en todas las variantes.
Muestras completas en
[`experiments/acquisition_reuse_5000_results.json`](experiments/acquisition_reuse_5000_results.json).
Validación conjunta registrada al realizar el experimento:
`.venv/bin/python -m pytest`, **169 pruebas correctas**.
