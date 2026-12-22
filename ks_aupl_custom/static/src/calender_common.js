/** @odoo-module **/
import { patch } from "@web/core/utils/patch";
import { CalendarCommonRenderer } from "@web/views/calendar/calendar_common/calendar_common_renderer";
import { localization } from "@web/core/l10n/localization";
import { renderToString } from "@web/core/utils/render";
import { getColor } from "@web/views/calendar/colors";
const { DateTime } = luxon;

patch(CalendarCommonRenderer.prototype, {
    onEventRender: function(info){
        const { el, event } = info;
        el.dataset.eventId = event.id;
        el.classList.add("o_event");
        const record = this.props.model.records[event.id];

        if (record) {
            // This is needed in order to give the possibility to change the event template.
            let title = record.title
            if (record.rawRecord){
                if (record.rawRecord?.origin){
                    title += " - " +  record.rawRecord?.origin
                }
                if (record.rawRecord?.product_id){
                    title += " - " + record.rawRecord?.product_id[1]
                }
                if (record.rawRecord?.product_qty){
                    title += " - " +  record.rawRecord?.product_qty
                }
            }
            const injectedContentStr = renderToString(this.constructor.eventTemplate, {
                ...record,
                title: title,
                startTime: this.getStartTime(record),
                endTime: this.getEndTime(record),
            });
            const domParser = new DOMParser();
            const { children } = domParser.parseFromString(injectedContentStr, "text/html").body;
            el.querySelector(".fc-content").replaceWith(...children);

            const color = getColor(record.colorIndex);
            if (typeof color === "string") {
                el.style.backgroundColor = color;
            } else if (typeof color === "number") {
                el.classList.add(`o_calendar_color_${color}`);
            } else {
                el.classList.add("o_calendar_color_0");
            }

            if (record.isHatched) {
                el.classList.add("o_event_hatched");
            }
            if (record.isStriked) {
                el.classList.add("o_event_striked");
            }
            if (record.duration <= 0.25) {
                el.classList.add("o_event_oneliner");
            }
            if (DateTime.now() >= record.end) {
                el.classList.add("o_past_event");
            }

            if (!record.isAllDay && !record.isTimeHidden && record.isMonth) {
                el.classList.add("o_event_dot");
            } else if (record.isAllDay) {
                el.classList.add("o_event_allday");
            }

            if (!el.classList.contains("fc-bg")) {
                const bg = document.createElement("div");
                bg.classList.add("fc-bg");
                el.appendChild(bg);
            }
        }
    }
});
