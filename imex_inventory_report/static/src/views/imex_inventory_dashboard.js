/** @odoo-module */

import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";
import { DateTimeInput } from "@web/core/datetime/datetime_input";
import { Many2XAutocomplete } from "@web/views/fields/relational_utils";
import { parseDate } from "@web/core/l10n/dates";

// Module-level shared state: survives back-button navigation within the
// same tab (bfcache) and is faster than localStorage.  It is lost on a
// full page reload — localStorage covers that case.
export let currentSessionFilters = {};

export class ImexInventoryDashBoard extends Component {
    static components = { DateTimeInput, Many2XAutocomplete };
    static props = ["list"];
    static template = "imex_inventory_report.ImexInventoryDashboard";

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");

        this.state = useState({
            date_from: "",
            date_to: "",
            warehouse_id: false,
            warehouse_name: "",
            from_warehouse_id: false,
            from_warehouse_name: "",
            to_warehouse_id: false,
            to_warehouse_name: "",
            location_id: false,
            location_name: "",
            exclude_scrap_reject: false,
            is_groupby_location: true,
            loading: false,
        });

        onWillStart(async () => {
            const LS_KEY = "imex_inventory_filters";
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

            this.state.date_from =
                filters.date_from && filters.date_from !== "1900-01-01"
                    ? filters.date_from
                    : "";
            this.state.date_to = filters.date_to || "";
            this.state.exclude_scrap_reject = filters.exclude_scrap_reject || false;
            this.state.is_groupby_location =
                filters.is_groupby_location !== undefined
                    ? filters.is_groupby_location
                    : true;

            if (filters.warehouse_id) {
                const names = await this.orm.call("stock.warehouse", "name_get", [
                    [filters.warehouse_id],
                ]);
                this.state.warehouse_id = filters.warehouse_id;
                this.state.warehouse_name = names[0]?.[1] || "";
            }
            if (filters.from_warehouse_id) {
                const names = await this.orm.call("stock.warehouse", "name_get", [
                    [filters.from_warehouse_id],
                ]);
                this.state.from_warehouse_id = filters.from_warehouse_id;
                this.state.from_warehouse_name = names[0]?.[1] || "";
            }
            if (filters.to_warehouse_id) {
                const names = await this.orm.call("stock.warehouse", "name_get", [
                    [filters.to_warehouse_id],
                ]);
                this.state.to_warehouse_id = filters.to_warehouse_id;
                this.state.to_warehouse_name = names[0]?.[1] || "";
            }
            if (filters.location_id) {
                const names = await this.orm.call("stock.location", "name_get", [
                    [filters.location_id],
                ]);
                this.state.location_id = filters.location_id;
                this.state.location_name = names[0]?.[1] || "";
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

    getWarehouseDomain() {
        return [];
    }

    getLocationDomain() {
        return [["usage", "=", "internal"]];
    }

    onDateFromChange(value) {
        this.state.date_from = value ? value.toFormat("yyyy-MM-dd") : "";
    }

    onDateToChange(value) {
        this.state.date_to = value ? value.toFormat("yyyy-MM-dd") : "";
    }

    onWarehouseUpdate(records) {
        if (records && records.length) {
            this.state.warehouse_id = records[0].id;
            this.state.warehouse_name = records[0].display_name;
        } else {
            this.state.warehouse_id = false;
            this.state.warehouse_name = "";
        }
    }

    onFromWarehouseUpdate(records) {
        if (records && records.length) {
            this.state.from_warehouse_id = records[0].id;
            this.state.from_warehouse_name = records[0].display_name;
        } else {
            this.state.from_warehouse_id = false;
            this.state.from_warehouse_name = "";
        }
    }

    onToWarehouseUpdate(records) {
        if (records && records.length) {
            this.state.to_warehouse_id = records[0].id;
            this.state.to_warehouse_name = records[0].display_name;
        } else {
            this.state.to_warehouse_id = false;
            this.state.to_warehouse_name = "";
        }
    }

    onLocationUpdate(records) {
        if (records && records.length) {
            this.state.location_id = records[0].id;
            this.state.location_name = records[0].display_name;
        } else {
            this.state.location_id = false;
            this.state.location_name = "";
        }
    }

    async applyFilters() {
        this.state.loading = true;
        try {
            const filters = {
                date_from: this.state.date_from || false,
                date_to: this.state.date_to || false,
                warehouse_id: this.state.warehouse_id,
                from_warehouse_id: this.state.from_warehouse_id,
                to_warehouse_id: this.state.to_warehouse_id,
                location_id: this.state.location_id,
                exclude_scrap_reject: this.state.exclude_scrap_reject,
                is_groupby_location: this.state.is_groupby_location,
            };
            await this.orm.call("imex.inventory.report", "refresh_report", [], {
                filters,
            });
            if (this.props.list) {
                await this.props.list.load();
            }
            // Sync the updated filters into globalContext so that tree-view
            // buttons (e.g. report_details) pick up the latest filter values.
            if (this.env.searchModel) {
                this.env.searchModel.globalContext = {
                    ...this.env.searchModel.globalContext,
                    filters,
                };
            }
            // Persist to session variable and localStorage so filters survive
            // back-button navigation and page reloads.
            currentSessionFilters = filters;
            try {
                localStorage.setItem("imex_inventory_filters", JSON.stringify(filters));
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
