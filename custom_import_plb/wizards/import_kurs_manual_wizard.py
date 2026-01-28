from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from datetime import datetime

class ImportKursManualWizard(models.TransientModel):
    _name = 'import.kurs.manual.wizard'
    _description = 'Wizard Input Kurs Manual'

    # --- Context Data ---
    target_model = fields.Char(required=True, readonly=True)
    target_id = fields.Integer(required=True, readonly=True)
    
    valuta_id = fields.Many2one('import.reference', string='Mata Uang', readonly=True)
    rate_date = fields.Date('Tanggal Berlaku', required=True, default=fields.Date.today)
    manual_rate = fields.Float('Nilai Kurs (IDR)', required=True, digits=(12, 2))

    # --- [NEW] LOGIKA PILIHAN SEARCH / BUAT ---
    mode = fields.Selection([
        ('existing', 'Pilih dari History (Update)'),
        ('new', 'Buat Label Baru')
    ], string="Metode Input", default='new', required=True)

    # Opsi 1: Dropdown History (Hanya munculkan yang Manual & State Confirmed)
    history_id = fields.Many2one('import.kurs.kemenkeu', string="Cari History Manual",
                                 domain="[('is_api_sourced', '=', False), ('state', '=', 'confirmed'), ('name', 'ilike', 'MANUAL')]")

    # Opsi 2: Input Label Baru
    reason_label = fields.Char('Label / Alasan Baru')

    @api.model
    def default_get(self, fields):
        res = super(ImportKursManualWizard, self).default_get(fields)
        active_model = self._context.get('active_model')
        active_id = self._context.get('active_id')
        if active_model and active_id:
            record = self.env[active_model].browse(active_id)
            res.update({
                'target_model': active_model,
                'target_id': active_id,
                'valuta_id': record.valuta_id.id if record.valuta_id else False
            })
        return res

    # UX Cerdas: Kalau pilih history, otomatis tarik angkanya
    @api.onchange('history_id')
    def _onchange_history_id(self):
        if self.history_id and self.valuta_id:
            line = self.history_id.line_ids.filtered(lambda l: l.valuta_id.id == self.valuta_id.id)
            if line:
                self.manual_rate = line.rate

    def action_apply_manual_rate(self):
        self.ensure_one()
        if self.manual_rate <= 0:
            raise ValidationError("Nilai Kurs harus lebih besar dari 0.")
        
        target_kurs_header = False
        ref_name = ""

        # ==========================================
        # SKENARIO 1: UPDATE EXISTING HISTORY
        # ==========================================
        if self.mode == 'existing':
            if not self.history_id:
                raise ValidationError("Anda memilih mode History, tapi belum memilih datanya.")
            
            target_kurs_header = self.history_id
            ref_name = target_kurs_header.name
            
            # Update Angkanya
            line = target_kurs_header.line_ids.filtered(lambda l: l.valuta_id.id == self.valuta_id.id)
            if line:
                line.write({'rate': self.manual_rate})
            else:
                target_kurs_header.write({
                    'line_ids': [(0, 0, {'valuta_id': self.valuta_id.id, 'rate': self.manual_rate})]
                })

        # ==========================================
        # SKENARIO 2: BUAT LABEL BARU
        # ==========================================
        else:
            if not self.reason_label:
                raise ValidationError("Mohon isi Label / Alasan untuk referensi baru.")
                
            date_str = self.rate_date.strftime('%Y-%m-%d')
            ref_name = f"MANUAL / {date_str} / {self.reason_label}"
            
            # Cek Duplikat (Find or Create Logic)
            existing = self.env['import.kurs.kemenkeu'].search([('name', '=', ref_name)], limit=1)
            
            if existing:
                target_kurs_header = existing
                # Update existing logic...
                line = target_kurs_header.line_ids.filtered(lambda l: l.valuta_id.id == self.valuta_id.id)
                if line: line.write({'rate': self.manual_rate})
                else: target_kurs_header.write({'line_ids': [(0, 0, {'valuta_id': self.valuta_id.id, 'rate': self.manual_rate})]})
            else:
                # Create New
                target_kurs_header = self.env['import.kurs.kemenkeu'].create({
                    'name': ref_name,
                    'state': 'confirmed',
                    'start_date': self.rate_date,
                    'end_date': self.rate_date,
                    'is_api_sourced': False,
                    'is_verified': True,
                    'line_ids': [(0, 0, {'valuta_id': self.valuta_id.id, 'rate': self.manual_rate})]
                })

        # ==========================================
        # UPDATE DOKUMEN TARGET
        # ==========================================
        target_record = self.env[self.target_model].browse(self.target_id)
        target_record.write({'ndpbm': self.manual_rate})
        target_record.message_post(body=f"Kurs Manual diterapkan: {self.manual_rate:,.2f} (Ref: {ref_name})")

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'BERHASIL (Manual)',
                'message': f"Kurs: {self.manual_rate:,.2f}\nRef: {ref_name}",
                'type': 'warning',
                'sticky': True,
                'next': {'type': 'ir.actions.act_window_close'}
            }
        }