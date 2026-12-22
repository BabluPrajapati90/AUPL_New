/** @odoo-module **/
import {ListRenderer} from "@web/views/list/list_renderer";
import {browser} from "@web/core/browser/browser";
import { patch } from "@web/core/utils/patch";


patch(ListRenderer.prototype, {
    /**
     * Add per-row color classes for reports that expose a group_color field.
     * @override
     */
    getRowClass(record) {
        const classes = super.getRowClass(...arguments);
        if (record.data.group_color) {
            return `${classes} o_mrp_group_${record.data.group_color}`;
        }
        return classes;
    },

    /**
     * Color the Difference column in the IM Material Reconciliation report:
     * red when consumption exceeds BOM, green when below.
     * @override
     */
    getCellClass(column, record) {
        const classes = super.getCellClass(...arguments);
        if (column.name === 'difference_qty') {
            const diff = record.data.difference_qty;
            if (diff > 0) {
                return `${classes} text-danger`;
            } else if (diff < 0) {
                return `${classes} text-success`;
            }
        }
        return classes;
    },

    /**
     * This is to override the default column width calculation and use the stored width from localStorage if available.
     * Remeber the column width is stored in localStorage when the user resizes the column.
     * @override
     */
    computeColumnWidthsFromContent() {
        const columnWidths =  super.computeColumnWidthsFromContent(...arguments);
        const table = this.tableRef.el;
        const thElements = [...table.querySelectorAll("thead th")];
        thElements.forEach((el, elIndex) => {
            const fieldName = $(el).data("name");
            if (
                !el.classList.contains("o_list_button") &&
                this.props.list.resModel &&
                fieldName &&
                browser.localStorage
            ) {
                const storedWidth = browser.localStorage.getItem(
                    `odoo.columnWidth.${this.props.list.resModel}.${fieldName}`
                );
                if (storedWidth) {
                    columnWidths[elIndex] = parseInt(storedWidth, 10);
                }
            }
        });
        return columnWidths;
    },

    /**
     * @override
     */
    onStartResize(ev) {
        super.onStartResize(...arguments);

        const resizeStoppingEvents = ["keydown", "mousedown", "mouseup"];
        const $th = $(ev.target.closest("th"));
        if (!$th || !$th.is("th")) {
            return;
        }
        const saveWidth = (saveWidthEv) => {
            if (saveWidthEv.type === "mousedown" && saveWidthEv.which === 1) {
                return;
            }
            ev.preventDefault();
            ev.stopPropagation();
            const fieldName = $th.length ? $th.data("name") : undefined;
            if (this.props.list.resModel && fieldName && browser.localStorage) {
                browser.localStorage.setItem(
                    "odoo.columnWidth." + this.props.list.resModel + "." + fieldName,
                    parseInt(($th[0].style.width || "0").replace("px", ""), 10) || 0
                );
            }
            for (const eventType of resizeStoppingEvents) {
                browser.removeEventListener(eventType, saveWidth);
            }
            document.activeElement.blur();
        };
        for (const eventType of resizeStoppingEvents) {
            browser.addEventListener(eventType, saveWidth);
        }
    },
});