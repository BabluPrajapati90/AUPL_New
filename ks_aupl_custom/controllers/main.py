from odoo import http, fields, _
from odoo.http import request
import json
import time
import logging
from werkzeug.exceptions import TooManyRequests, BadRequest, InternalServerError

_logger = logging.getLogger(__name__)


class CRMLeadAPI(http.Controller):
    """Controller for handling CRM lead creation via API"""

    # Configuration constants
    RATE_LIMIT_SECONDS = 60  # 1 minute per request per session/IP
    DUPLICATE_WINDOW_HOURS = 1  # Window to check for duplicate leads

    @http.route('/api/create_lead', type='json', auth='public', methods=['POST'],cors="*", csrf=False)
    def create_lead(self, **post):
        """Create a new CRM lead from API request data"""
        try:
            self._check_rate_limit()
            data = self._validate_and_parse_data()

            # Check for duplicates before creating
            if self._is_duplicate_lead(data):
                return self._json_response(
                    success=False,
                    error=_('A lead was already submitted recently with the same interest.'),
                    status=409
                )

            # Create the lead
            lead = self._create_crm_lead(data)

            # Update rate limit timestamp
            self._update_rate_limit_timestamp()

            return self._json_response(
                success=True,
                data={'id': lead.id},
                status=201
            )

        except TooManyRequests as e:
            return self._json_response(success=False, error=str(e), status=429)
        except BadRequest as e:
            return self._json_response(success=False, error=str(e), status=400)
        except Exception as e:
            _logger.exception("Error creating lead: %s", str(e))
            return self._json_response(
                success=False,
                error=_('An unexpected error occurred. Please try again later.'),
                status=500
            )

    def _check_rate_limit(self):
        """Check if request is within rate limits"""
        session = request.session
        now = time.time()

        # Get last request time, either from session or from IP (fallback)
        last_request_time = session.get('last_lead_time')
        if last_request_time and now - last_request_time < self.RATE_LIMIT_SECONDS:
            raise TooManyRequests(_('Please wait before submitting again.'))

    def _validate_and_parse_data(self):
        """Validate and sanitize input data"""
        try:
            data = json.loads(request.httprequest.data or '{}')
        except json.JSONDecodeError:
            raise BadRequest(_('Invalid JSON data'))

        # Extract and sanitize fields
        name = (data.get('name') or '').strip()
        email = (data.get('email') or '').strip()
        contact_no = (data.get('contact_no') or '').strip()
        company_name = (data.get('company_name') or '').strip()
        interested_in = (data.get('interested_in') or '').strip()
        comments = (data.get('comments') or '').strip()

        # Required field validation
        if not name or not contact_no:
            raise BadRequest(_('Name and Contact Number are required.'))

        return {
            'name': name,
            'email': email,
            'contact_no': contact_no,
            'company_name': company_name,
            'interested_in': interested_in,
            'comments': comments
        }

    def _is_duplicate_lead(self, data):
        """Check if this appears to be a duplicate lead"""
        if not data.get('email') or not data.get('interested_in'):
            return False

        # Time window for duplicate check
        time_ago = fields.Datetime.subtract(fields.Datetime.now(),
                                            hours=self.DUPLICATE_WINDOW_HOURS)

        # Search for existing lead
        return bool(request.env['crm.lead'].sudo().search([
            ('email_from', '=', data['email']),
            ('description', 'ilike', f"Interested in: {data['interested_in']}"),
            ('create_date', '>=', time_ago)
        ], limit=1))

    def _create_crm_lead(self, data):
        """Create the CRM lead record"""
        # Prepare description with proper formatting
        description = f"""<p><strong>Interested in:</strong> {data['interested_in'] or 'N/A'}</p>
        <p><strong>Comments:</strong> {data['comments'] or 'N/A'}</p>"""

        # Get source from reference
        utm = request.env.ref('ks_aupl_custom.utm_source_aupl_website', False)

        # Create lead with sanitized data
        return request.env['crm.lead'].sudo().create({
            'name': f"Lead from {data['name']}",
            'contact_name':data['name'],
            'partner_name': data['company_name'] or data['name'],
            'phone': data['contact_no'],
            'email_from': data['email'],
            'description': description,
            'source_id': utm and utm.id or False,
            'type': 'lead',
        })

    def _update_rate_limit_timestamp(self):
        """Update the rate limit timestamp"""
        request.session['last_lead_time'] = time.time()

    def _json_response(self, success=True, error=None, data=None, status=200):
        """Create a standardized JSON response with CORS support"""
        content = {'success': success}
        if error:
            content['error'] = error
        if data:
            content.update(data)

        headers = [
            ('Content-Type', 'application/json'),
            ('Access-Control-Allow-Origin', '*'),  # Allow all domains (or specify one)
            ('Access-Control-Allow-Methods', 'POST, OPTIONS'),
            ('Access-Control-Allow-Headers', 'Content-Type'),
        ]

        _logger.exception("API Lead Created")
        return http.Response(
            json.dumps(content),
            headers=headers,
            status=status
        )