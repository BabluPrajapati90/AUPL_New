/** @odoo-module */

import { registry } from "@web/core/registry";
import { listView } from "@web/views/list/list_view";
import { ListController } from "@web/views/list/list_controller";
import { ListRenderer } from "@web/views/list/list_renderer";
import { JobworkSalesReconciliationDashBoard } from "@ks_aupl_custom/views/jobwork_sales_reconciliation_dashboard";

export class JobworkSalesReconciliationListController extends ListController {}

export class JobworkSalesReconciliationRenderer extends ListRenderer {}

JobworkSalesReconciliationRenderer.template = "ks_aupl_custom.JobworkSalesReconciliationListView";
JobworkSalesReconciliationRenderer.components = Object.assign(
    {},
    ListRenderer.components,
    { JobworkSalesReconciliationDashBoard }
);

export const JobworkSalesReconciliationListView = {
    ...listView,
    Controller: JobworkSalesReconciliationListController,
    Renderer: JobworkSalesReconciliationRenderer,
};

registry.category("views").add("jobwork_sales_reconciliation_dashboard_list", JobworkSalesReconciliationListView);
