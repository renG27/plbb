from odoo import models, fields, api

class ImportJobLog(models.Model):
    _name = 'import.job.log'
    _description = 'History Log Integrasi Ceisa'
    _order = 'create_date desc'

    job_id = fields.Many2one('import.job', string='Job Referensi', required=True, ondelete='cascade')
    
    name = fields.Char('Judul / Action', required=True)
    status = fields.Selection([
        ('success', 'Sukses'),
        ('failed', 'Gagal / Error'),
        ('reject', 'Reject Ceisa')
    ], string='Status', required=True)
    
    message = fields.Text('Pesan Respon')
    raw_response = fields.Text('Raw Data (JSON/XML)', help="Data mentah dari API untuk debugging")
    
    create_date = fields.Datetime('Waktu', readonly=True)