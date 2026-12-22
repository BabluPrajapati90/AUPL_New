/** @odoo-module */

import { registry } from "@web/core/registry";
import { listView } from "@web/views/list/list_view";
import { ListController } from "@web/views/list/list_controller";
import { ListRenderer } from "@web/views/list/list_renderer";
import { ImexInventoryDashBoard, currentSessionFilters } from "@imex_inventory_report/views/imex_inventory_dashboard";

export class ImexInventoryListController extends ListController {
    /**
     * Intercept the report_details button before Odoo evaluates its
     * context attribute.  The context attribute only sees the *original*
     * action context (from the wizard), which never changes when the user
     * clicks Apply in the OWL dashboard.  We inject the latest filters
     * (session variable + localStorage) directly into clickParams.context
     * so report_details() receives the current date range, warehouses, etc.
     */
    async beforeExecuteActionButton(clickParams) {
        if (clickParams.name === "report_details") {
            // 1. Current session filters (fastest, survives back-button via bfcache)
            let filters = {};
            if (Object.keys(currentSessionFilters).length > 0) {
                filters = currentSessionFilters;
            } else {
                // 2. localStorage fallback (survives page reload)
                try {
                    const saved = localStorage.getItem("imex_inventory_filters");
                    if (saved) {
                        filters = JSON.parse(saved);
                    }
                } catch (e) {
                    /* ignore parse errors */
                }
            }

            // Build a new context object that merges the original button
            // context with our injected filters.  The filters key wins.
            const originalContext =
                typeof clickParams.context === "string"
                    ? {} // will be evaluated later by Odoo; we overwrite below
                    : clickParams.context || {};

            clickParams.context = {
                ...originalContext,
                filters: { ...(originalContext.filters || {}), ...filters },
            };
        }
        return super.beforeExecuteActionButton(clickParams);
    }
}

export class ImexInventoryDashBoardRenderer extends ListRenderer {}

ImexInventoryDashBoardRenderer.template = "imex_inventory_report.ImexInventoryListView";
ImexInventoryDashBoardRenderer.components = Object.assign(
    {},
    ListRenderer.components,
    { ImexInventoryDashBoard }
);

export const ImexInventoryDashBoardListView = {
    ...listView,
    Controller: ImexInventoryListController,
    Renderer: ImexInventoryDashBoardRenderer,
};

registry.category("views").add("imex_inventory_dashboard_list", ImexInventoryDashBoardListView);
