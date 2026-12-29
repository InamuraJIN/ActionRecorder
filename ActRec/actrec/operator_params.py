"""
Helpers to show the keyword arguments of a recorded ``bpy.ops.*(...)`` command as
typed GUI parameters (like the inputs of a Geometry Nodes node) in the macro editor.
"""
# region Imports
import ast
import json
import re

import bpy
# endregion

# True while params are populated / written back by code, so update callbacks are ignored
syncing = False
# True when the user changed a parameter in the GUI and the command must be rebuilt
dirty = False
# names of the parameters, which the user wants to delete
pending_remove = []
# number of rows of the parameter list in the popup (it scrolls when there are more parameters)
MAX_VISIBLE = 6

_OPERATOR_RE = re.compile(r"^bpy\.ops\.\w+\.\w+$")
_enum_cache = {}

# kind -> name of the property slot of AR_macro_param which is drawn for it
KIND_SLOTS = {
    'BOOL': 'bool_value',
    'BOOL_VEC3': 'bool_vec3',
    'INT': 'int_value',
    'FLOAT': 'float_value',
    'ANGLE': 'angle_value',
    'FLOAT_VEC2': 'float_vec2',
    'FLOAT_VEC3': 'float_vec3',
    'FLOAT_VEC4': 'float_vec4',
    'ANGLE_VEC3': 'euler_vec3',
    'STRING': 'string_value',
    'ENUM': 'enum_value',
    'RAW': 'raw_value',
}


def get_rna(op_id: str):
    """get the rna type of an operator given as "bpy.ops.<module>.<name>" or None"""
    parts = op_id.split('.')
    if len(parts) != 4 or parts[0] != 'bpy' or parts[1] != 'ops':
        return None
    try:
        return getattr(getattr(bpy.ops, parts[2]), parts[3]).get_rna_type()
    except Exception:
        return None


def get_enum_items(op_id: str, name: str) -> list:
    """enum items of an operator property (cached, Blender needs a persistent reference)"""
    key = (op_id, name)
    items = _enum_cache.get(key)
    if items is None:
        rna = get_rna(op_id)
        prop = rna.properties.get(name) if rna else None
        items = []
        if prop is not None and prop.type == 'ENUM':
            items = [(i.identifier, i.name, i.description) for i in prop.enum_items]
        if not items:
            items = [('NONE', "None", "")]
        _enum_cache[key] = items
    return items


def parse_operator_command(command: str):
    """
    split an operator command into its parts

    Returns:
        tuple[str, list[str], list[tuple[str, str]]] | None:
        (operator id, source of positional arguments, [(kwarg name, kwarg source)]) or None if not parsable
    """
    src = command.strip()
    if not src.startswith("bpy.ops."):
        return None
    try:
        call = ast.parse(src, mode='eval').body
    except SyntaxError:
        return None
    if not isinstance(call, ast.Call):
        return None
    op_id = ast.unparse(call.func)
    if not _OPERATOR_RE.match(op_id):
        return None
    positional = [ast.get_source_segment(src, arg) for arg in call.args]
    kwargs = []
    for keyword in call.keywords:
        if keyword.arg is None:  # **kwargs
            return None
        kwargs.append((keyword.arg, ast.get_source_segment(src, keyword.value)))
    if any(s is None for s in positional) or any(s is None for _, s in kwargs):
        return None
    return op_id, positional, kwargs


def classify(rna, name: str, value_src: str):
    """
    decide how a keyword argument is displayed

    Returns:
        tuple[str, object]: (kind, value) kind is a key of KIND_SLOTS
    """
    try:
        value = ast.literal_eval(value_src)
    except Exception:
        return 'RAW', None
    prop = rna.properties.get(name) if rna else None
    if prop is None:
        return 'RAW', None
    try:
        length = getattr(prop, 'array_length', 0)
        prop_type = prop.type
        is_seq = isinstance(value, (tuple, list))
        is_number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)  # noqa: E731
        if prop_type == 'BOOLEAN':
            if length == 0 and isinstance(value, (bool, int)):
                return 'BOOL', bool(value)
            if length == 3 and is_seq and len(value) == 3:
                return 'BOOL_VEC3', [bool(v) for v in value]
        elif prop_type == 'INT':
            if length == 0 and isinstance(value, int) and not isinstance(value, bool):
                return 'INT', value
        elif prop_type == 'FLOAT':
            if length == 0 and is_number(value):
                return ('ANGLE' if prop.subtype == 'ANGLE' else 'FLOAT'), float(value)
            if length in (2, 3, 4) and is_seq and len(value) == length and all(is_number(v) for v in value):
                value = [float(v) for v in value]
                if length == 3 and prop.subtype == 'EULER':
                    return 'ANGLE_VEC3', value
                return 'FLOAT_VEC%d' % length, value
        elif prop_type == 'STRING':
            if isinstance(value, str):
                return 'STRING', value
        elif prop_type == 'ENUM':
            if not prop.is_enum_flag and isinstance(value, str) \
                    and value in [item.identifier for item in prop.enum_items]:
                return 'ENUM', value
    except Exception:
        pass
    return 'RAW', None


def fmt_float(value: float) -> str:
    return repr(float('%.7g' % value))


def format_param(param) -> str:
    """python source of the current value of a parameter"""
    kind = param.kind
    if kind == 'RAW':
        return param.raw_value.strip() or 'None'
    if kind == 'BOOL':
        return repr(bool(param.bool_value))
    if kind == 'BOOL_VEC3':
        return "(%s)" % ", ".join(repr(bool(v)) for v in param.bool_vec3)
    if kind == 'INT':
        return repr(int(param.int_value))
    if kind == 'FLOAT':
        return fmt_float(param.float_value)
    if kind == 'ANGLE':
        return fmt_float(param.angle_value)
    if kind in ('FLOAT_VEC2', 'FLOAT_VEC3', 'FLOAT_VEC4', 'ANGLE_VEC3'):
        values = getattr(param, KIND_SLOTS[kind])
        return "(%s)" % ", ".join(fmt_float(v) for v in values)
    if kind == 'STRING':
        return repr(param.string_value)
    if kind == 'ENUM':
        return repr(param.enum_value)
    return param.raw_value


def populate(params, op_id: str, positional: list, kwargs: list) -> str:
    """fill the params collection, returns the json of the positional arguments"""
    global syncing
    previous = syncing
    syncing = True
    try:
        params.clear()
        rna = get_rna(op_id)
        for name, value_src in kwargs:
            param = params.add()
            param.name = name
            param.op_id = op_id
            prop = rna.properties.get(name) if rna else None
            param.label = prop.name if prop is not None and prop.name else name
            kind, value = classify(rna, name, value_src)
            param.kind = kind
            param.raw_value = value_src
            param.src = value_src
            if kind == 'BOOL':
                param.bool_value = value
            elif kind == 'BOOL_VEC3':
                param.bool_vec3 = value
            elif kind == 'INT':
                param.int_value = value
            elif kind == 'FLOAT':
                param.float_value = value
            elif kind == 'ANGLE':
                param.angle_value = value
            elif kind in ('FLOAT_VEC2', 'FLOAT_VEC3', 'FLOAT_VEC4', 'ANGLE_VEC3'):
                setattr(param, KIND_SLOTS[kind], value)
            elif kind == 'STRING':
                param.string_value = value
            elif kind == 'ENUM':
                param.enum_value = value
            param.fmt0 = format_param(param)  # formatted initial value, to detect changes
    finally:
        syncing = previous
    return json.dumps(positional)


def build_command(op_id: str, positional_json: str, params) -> str:
    """create the command string out of the parameters"""
    args = list(json.loads(positional_json or "[]"))
    for param in params:
        value = format_param(param)
        if value == param.fmt0:  # unchanged: keep the original text (e.g. 2 instead of 2.0)
            value = param.src
        args.append("%s=%s" % (param.name, value))
    return "%s(%s)" % (op_id, ", ".join(args))


def draw_param(layout, param) -> None:
    """draw a parameter in a single row (a list item must always have the same height)"""
    slot = KIND_SLOTS.get(param.kind, 'raw_value')
    if param.kind in ('BOOL_VEC3', 'FLOAT_VEC2', 'FLOAT_VEC3', 'FLOAT_VEC4', 'ANGLE_VEC3'):
        row = layout.row(align=True)
        row.label(text=param.label)
        row.prop(param, slot, text="")  # components are placed side by side inside of a row
    else:
        layout.prop(param, slot, text=param.label)
