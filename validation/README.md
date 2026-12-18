# Validación de nombres y rutas

## Procedencia

El código de este módulo deriva del directorio
[`pathvalidate/`](https://github.com/thombashi/pathvalidate/tree/master/pathvalidate)
del proyecto [pathvalidate](https://github.com/thombashi/pathvalidate), de
Tsuyoshi Hombashi.

Se copió directamente desde GitHub, de la rama `master`, sin clonar el
repositorio. No se registró el commit exacto de origen ni se confirmó una
versión publicada concreta. El enlace a `master` puede cambiar y no identifica
una instantánea del código copiado.

## Adaptaciones para PathAtlas

- Soporte exclusivo para Linux.
- Incorporación de dataclasses.

## Normalización y reservas

La normalización de nombres corresponde a `utils/text_utils.py`. `_symbols.py`
se conserva como referencia histórica y no participa en el flujo activo.

Las reservas personalizadas están suspendidas temporalmente: los parámetros
`additional_reserved_names`, `check_reserved` y `reserved_name_handler` se
conservan por compatibilidad, pero no rechazan ni modifican nombres por reservas.
Los handlers y las excepciones siguen disponibles. La lógica de comprobación y
reemplazo queda comentada; sus pruebas anteriores se omiten hasta reactivarla.
Antes de reactivarla debe resolverse el caso de reservas encadenadas, como
`privado` y `privado_`.

## Límites en bytes

Los validadores y sanitizadores consultan `PC_NAME_MAX` para nombres y
`PC_PATH_MAX` para rutas mediante los auxiliares de `_const.py`. Al límite de
rutas se le resta el byte del terminador nulo. La extensión cuenta como parte
del nombre y los separadores cuentan como parte de la ruta.

Las clases y funciones públicas aceptan `directory=Path(...)` para indicar un
directorio existente del sistema de archivos de destino; por defecto consultan
el directorio actual. Los límites se consultan al construir cada instancia.
Una ruta puede cruzar montajes: no se consultan sus componentes por separado.

`max_len` permite imponer un límite menor; un valor no positivo (o `None` en
los wrappers que lo admiten) selecciona el límite consultado. Si la consulta
no está disponible, se requiere un máximo explícito. En las APIs de rutas,
el límite de cada componente también debe estar disponible para construir
el validador/sanitizador de nombres interno.

Por ejemplo: `FileNameValidator(directory=Path("/mnt/destino"))`.

## Licencia

El código original se distribuye bajo licencia MIT. Su copyright y el texto
completo de la licencia se conservan en [LICENSE](LICENSE).

Las modificaciones para PathAtlas se distribuyen también bajo licencia MIT,
con copyright (c) 2026 Lash; véase la [licencia principal](../LICENSE).
Al redistribuir este módulo, deben acompañarlo los avisos de copyright y el
texto de la licencia correspondientes.
