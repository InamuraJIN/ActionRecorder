# region Imports
# blender modules
import bpy
from bpy.types import UIList
from .. import operator_params
# endregion

# region UIList


class AR_UL_macros(UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index) -> None:
        self.use_filter_show = False
        self.use_filter_sort_lock = True
        row = layout.row(align=True)
        row.alert = item.alert
        row.prop(item, 'active', text="")
        ops = row.operator("ar.macro_edit", text=item.label, emboss=False)  # double click opens the editor
        ops.id = item.id
        ops.index = index


class AR_UL_macro_params(UIList):
    """scrollable list of the parameters of an operator command (macro edit popup)"""
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index) -> None:
        row = layout.row(align=True)
        row.prop(item, 'remove', text="", icon='X')  # remove only this parameter
        col = row.column(align=True)
        col.use_property_split = False
        operator_params.draw_param(col, item)
# endregion


classes = [
    AR_UL_macros,
    AR_UL_macro_params
]

# region Registration


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)
# endregion
