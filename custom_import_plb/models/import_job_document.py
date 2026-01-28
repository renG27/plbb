from odoo import models, fields
# --- MODEL TAMBAHAN: DOKUMEN PENDUKUNG ---
class ImportJobDocument(models.Model):
    _name = 'import.job.document'
    _description = 'Line Dokumen Import'

    job_id = fields.Many2one('import.job', string='Job Reference')
    
    type_id = fields.Many2one('import.reference', string='Jenis Dokumen', 
                              domain=[('category', '=', 'doc_type')], required=True)
    
    doc_no = fields.Char('Nomor Dokumen', required=True)
    doc_date = fields.Date('Tanggal Dokumen')
    
    file_upload = fields.Binary('File Upload', required=True)
    file_name = fields.Char('File Name')

