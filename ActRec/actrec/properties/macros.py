# region Imports
# blender modules
import bpy
from bpy.types import PropertyGroup
from bpy.props import (
    StringProperty, BoolProperty, IntProperty, FloatProperty, FloatVectorProperty, BoolVectorProperty, EnumProperty
)
from .. import operator_params
# endregion


def _param_update(self, context) -> None:
    if not operator_params.syncing:
        operator_params.dirty = True


def _enum_items(self, context):
    return operator_params.get_enum_items(self.op_id, self.name)


def _param_remove_update(self, context) -> None:
    if operator_params.syncing or not self.remove:
        return
    operator_params.pending_remove.append(self.name)
    operator_params.dirty = True


class AR_macro_param(PropertyGroup):
    """one keyword argument of an operator command, displayed as typed GUI parameter"""
    # name: keyword of the argument
    label: StringProperty()
    op_id: StringProperty()
    kind: StringProperty(default='RAW')
    remove: BoolProperty(
        name="Remove",
        description="Remove this parameter from the operator",
        update=_param_remove_update
    )
    src: StringProperty()
    fmt0: StringProperty()
    bool_value: BoolProperty(update=_param_update)
    bool_vec3: BoolVectorProperty(size=3, update=_param_update)
    int_value: IntProperty(update=_param_update)
    float_value: FloatProperty(precision=4, update=_param_update)
    # ANGLE: stored in radians, displayed according to the scene unit settings
    angle_value: FloatProperty(subtype='ANGLE', precision=4, update=_param_update)
    float_vec2: FloatVectorProperty(size=2, precision=4, update=_param_update)
    float_vec3: FloatVectorProperty(size=3, precision=4, update=_param_update)
    float_vec4: FloatVectorProperty(size=4, precision=4, update=_param_update)
    euler_vec3: FloatVectorProperty(size=3, subtype='EULER', precision=4, update=_param_update)
    string_value: StringProperty(update=_param_update)
    enum_value: EnumProperty(items=_enum_items, update=_param_update)
    raw_value: StringProperty(update=_param_update)


class AR_macro_multiline(PropertyGroup):
    def get_text(self) -> str:
        """
        default Blender property getter

        Returns:
            str: text of the multiline macro
        """
        return self.get('text', '')

    def set_text(self, value: str) -> None:
        """
        set the text of the multiline macro and update to True

        Args:
            value (str): text for the multiline macro
        """
        self['text'] = value
        self['update'] = True

    def get_update(self) -> bool:
        """
        reset update back to false but the previous value will be passed on

        Returns:
            bool: state of update
        """
        value = self.get('update', False)
        self['update'] = False
        return value
    text: StringProperty(get=get_text, set=set_text)
    update: BoolProperty(get=get_update)


class AR_event_object_name(PropertyGroup):
    name: StringProperty(
        name="Object",
        description="Choose an Object which get select when this Event is played",
        default=""
    )


classes = [
    AR_macro_param,
    AR_macro_multiline,
    AR_event_object_name
]

# region Registration


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)
# endregion
