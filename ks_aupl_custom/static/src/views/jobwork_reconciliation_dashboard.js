/** @odoo-module */

import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";
import { DateTimeInput } from "@web/core/datetime/datetime_input";
import { Many2XAutocomplete } from "@web/views/fields/relational_utils";
import { parseDate } from "@web/core/l10n/dates";

export let currentJobworkFilters = {};

export class JobworkReconciliationDashBoard extends Component {
    static components = { DateTimeInput, Many2XAutocomplete };
    static props = ["list"];
    static template = "ks_aupl_custom.JobworkReconciliationDashboard";

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.action = useService("action");

        this.state = useState({
            customer_id: false,
            customer_name: "",
            date_from: "",
            date_to: "",
            show_linked_sfg: false,
            loading: false,
        });

        onWillStart(async () => {
            const LS_KEY = "jobwork_reconciliation_filters";
            const globalFilters = this.env.searchModel?.globalContext?.filters;
            const wizardId = this.env.searchModel?.globalContext?.default_wizard_id;
            let filters = {};

            if (Object.keys(currentJobworkFilters).length > 0) {
                filters = currentJobworkFilters;
            } else if (globalFilters !== undefined) {
                filters = globalFilters;
            } else {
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
            this.state.show_linked_sfg = filters.show_linked_sfg || false;

            if (filters.customer_id) {
                const names = await this.orm.call("res.partner", "name_get", [[filters.customer_id]]);
                this.state.customer_id = filters.customer_id;
                this.state.customer_name = names[0]?.[1] || "";
            }

            // Store wizard id for refresh calls.
            this.wizardId = wizardId || filters.wizard_id || false;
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

    onCustomerUpdate(records) {
        if (records && records.length) {
            this.state.customer_id = records[0].id;
            this.state.customer_name = records[0].display_name;
        } else {
            this.state.customer_id = false;
            this.state.customer_name = "";
        }
    }

    onDateFromChange(value) {
        this.state.date_from = value ? value.toFormat("yyyy-MM-dd") : "";
    }

    onDateToChange(value) {
        this.state.date_to = value ? value.toFormat("yyyy-MM-dd") : "";
    }

    async applyFilters() {
        if (!this.wizardId) {
            this.notification.add("No wizard session found. Please reopen the report.", { type: "danger" });
            return;
        }
        if (!this.state.customer_id) {
            this.notification.add("Customer is required.", { type: "danger" });
            return;
        }

        this.state.loading = true;
        try {
            const filters = {
                customer_id: this.state.customer_id,
                date_from: this.state.date_from || false,
                date_to: this.state.date_to || false,
                show_linked_sfg: this.state.show_linked_sfg,
                wizard_id: this.wizardId,
            };
            await this.orm.call("jobwork.reconciliation.wizard", "action_refresh_report", [this.wizardId], {
                filters,
            });
            if (this.props.list) {
                await this.props.list.load();
            }
            if (this.env.searchModel) {
                this.env.searchModel.globalContext = {
                    ...this.env.searchModel.globalContext,
                    filters,
                };
            }
            currentJobworkFilters = filters;
            try {
                localStorage.setItem("jobwork_reconciliation_filters", JSON.stringify(filters));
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
