/** @odoo-module **/

import { Component, useState, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class TrainingDashboard extends Component {
    static template = "training_calendar.TrainingDashboard";

    setup() {
        this.rpc = useService("rpc");
        this.state = useState({
            data: [],
            months: [],
            year: new Date().getFullYear(),
            loading: true
        });

        onWillStart(async () => {
            await this.loadDashboardData();
        });
    }

    async loadDashboardData() {
        this.state.loading = true;
        try {
            const result = await this.rpc("/training/dashboard/data", {
                year: this.state.year
            });
            this.state.data = result.data;
            this.state.months = result.months;
            this.state.year = result.year;
        } catch (error) {
            console.error("Error loading dashboard data:", error);
        } finally {
            this.state.loading = false;
        }
    }

    async onYearChange(event) {
        this.state.year = parseInt(event.target.value);
        await this.loadDashboardData();
    }

    async refreshData() {
        await this.loadDashboardData();
    }

    getTotalTrainings(rowData) {
        return Object.values(rowData.months).reduce((sum, monthData) => sum + monthData.count, 0);
    }

    // Helper method to get year range (current year ±2)
    getYearRange() {
        const currentYear = new Date().getFullYear();
        const years = [];
        for (let i = currentYear - 2; i <= currentYear + 2; i++) {
            years.push(i);
        }
        return years;
    }
    async onBadgeClick(trainingNameId, month, trainingIds) {
        const action = {
            type: 'ir.actions.act_window',
            name: `Training Records - ${month}`,
            res_model: 'training.session',  // Replace with your actual model name
            view_mode: 'list,form',
            views: [[false, 'list'], [false, 'form']],
            domain: [['id', 'in', trainingIds]],
            target: 'current',
        };

        return this.env.services.action.doAction(action);
    }
    async exportToExcel() {
        try {
            const url = `/training/dashboard/export_excel?year=${this.state.year}`;
            window.open(url, '_blank');
        } catch (error) {
            console.error("Error exporting to Excel:", error);
        }
    }
}

registry.category("actions").add("training_dashboard", TrainingDashboard);