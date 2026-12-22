/** @odoo-module */

import { registry } from "@web/core/registry";
import { listView } from "@web/views/list/list_view";
import { ListController } from "@web/views/list/list_controller";
import { ListRenderer } from "@web/views/list/list_renderer";
import { JobworkReconciliationDashBoard } from "@ks_aupl_custom/views/jobwork_reconciliation_dashboard";

export class JobworkReconciliationListController extends ListController {}

export class JobworkReconciliationRenderer extends ListRenderer {}

JobworkReconciliationRenderer.template = "ks_aupl_custom.JobworkReconciliationListView";
JobworkReconciliationRenderer.components = Object.assign(
    {},
    ListRenderer.components,
    { JobworkReconciliationDashBoard }
);

export const JobworkReconciliationListView = {
    ...listView,
    Controller: JobworkReconciliationListController,
    Renderer: JobworkReconciliationRenderer,
};

registry.category("views").add("jobwork_reconciliation_dashboard_list", JobworkReconciliationListView);
