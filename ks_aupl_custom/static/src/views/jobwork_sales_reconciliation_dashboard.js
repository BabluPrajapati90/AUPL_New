/** @odoo-module */

import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";
import { DateTimeInput } from "@web/core/datetime/datetime_input";
import { Many2XAutocomplete } from "@web/views/fields/relational_utils";
import { parseDate } from "@web/core/l10n/dates";

// Module-level shared state: survives back-button navigation within the
// same tab (bfcache) and is lost on a full page reload — localStorage covers
// that case.
export let currentSessionFilters = {};

export class JobworkSalesReconciliationDashBoard extends Component {
    static components = { DateTimeInput, Many2XAutocomplete };
    static props = ["list"];
    static template = "ks_aupl_custom.JobworkSalesReconciliationDashboard";

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");

        this.state = useState({
            date_from: "",
            date_to: "",
            customer_id: false,
            customer_name: "",
            show_linked_sfg: true,
            loading: false,
        });

        onWillStart(async () => {
            const LS_KEY = "jobwork_sales_reconciliation_filters";
            const globalFilters = this.env.searchModel?.globalContext?.filters;
            let filters = {};

            // 1. Current session (survives back-button via bfcache)
            if (Object.keys(currentSessionFilters).length > 0) {
                filters = currentSessionFilters;
            }
            // 2. Fresh wizard open — use wizard filters, but DON'T overwrite
            //    localStorage here (applyFilters does that when user clicks Apply).
            else if (globalFilters !== undefined) {
                filters = globalFilters;
            }
            // 3. Page reload or fresh tab — restore from localStorage
            else {
                try {
                    const saved = localStorage.getItem(LS_KEY);
                    if (saved) {
                        filters = JSON.parse(saved);
                    }
                } catch (e) {
                    /* ignore parse errors */
                }
            }

            this.state.date_from = filters.date_from || "";
            this.state.date_to = filters.date_to || "";
            this.state.show_linked_sfg =
                filters.show_linked_sfg !== undefined ? filters.show_linked_sfg : true;

            if (filters.customer_id) {
                const names = await this.orm.call("res.partner", "name_get", [
                    [filters.customer_id],
                ]);
                this.state.customer_id = filters.customer_id;
                this.state.customer_name = names[0]?.[1] || "";
            }
        });
    }

    get dateFromValue() {
        if (!this.state.date_from) return null;
        try {
            return parseDate(this.state.date_from);
        } catch {
            return null;
        }
    }

    get dateToValue() {
        if (!this.state.date_to) return null;
        try {
            return parseDate(this.state.date_to);
        } catch {
            return null;
        }
    }

    get m2oActiveActions() {
        return { create: false, createEdit: false, write: false };
    }

    getCustomerDomain() {
        return [["customer_rank", ">", 0]];
    }

    onDateFromChange(value) {
        this.state.date_from = value ? value.toFormat("yyyy-MM-dd") : "";
    }

    onDateToChange(value) {
        this.state.date_to = value ? value.toFormat("yyyy-MM-dd") : "";
    }

    onCustomerUpdate(records) {
        if (records && records.length) {
            this.state.customer_id = records[0].id;
            this.state.customer_name = records[0].display_name;
        } else {
            this.state.customer_id = false;
            this.state.customer_name = "";
        }
    }

    async applyFilters() {
        this.state.loading = true;
        try {
            const filters = {
                customer_id: this.state.customer_id,
                date_from: this.state.date_from || false,
                date_to: this.state.date_to || false,
                show_linked_sfg: this.state.show_linked_sfg,
            };

            const wizardId = this.env.searchModel?.globalContext?.default_wizard_id;
            if (!wizardId) {
                this.notification.add("Wizard not found. Please reopen the report.", {
                    type: "warning",
                });
                return;
            }

            await this.orm.call(
                "jobwork.sales.reconciliation.wizard",
                "action_refresh_report",
                [wizardId],
                { filters }
            );

            if (this.props.list) {
                await this.props.list.load();
            }

            // Sync the updated filters into globalContext.
            if (this.env.searchModel) {
                this.env.searchModel.globalContext = {
                    ...this.env.searchModel.globalContext,
                    filters,
                };
            }

            // Persist to session variable and localStorage.
            currentSessionFilters = filters;
            try {
                localStorage.setItem("jobwork_sales_reconciliation_filters", JSON.stringify(filters));
            } catch (e) {
                /* storage may be restricted */
            }

            this.notification.add("Report updated", { type: "success" });
        } catch (err) {
            this.notification.add("Failed to refresh report", { type: "danger" });
            console.error(err);
        } finally {
            this.state.loading = false;
        }
    }
}
