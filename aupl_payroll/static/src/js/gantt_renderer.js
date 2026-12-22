/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { GanttRenderer } from "@web_gantt/gantt_renderer";

// Save the original getDisplayName method
const originalGetDisplayName = GanttRenderer.prototype.getDisplayName;

patch(GanttRenderer.prototype, {
    getDisplayName: function (pill) {
        // Call the original method to get the default display name
        const originalName = originalGetDisplayName.call(this, pill);
        const shortCode = pill.record.short_code || '';
        if (this.model.metaData.scale.description == 'Month' && shortCode){
            return shortCode
        }
        // Combine the short_code with the original display name
        return shortCode ? `${shortCode}- ${originalName}` : originalName;
    },
});

