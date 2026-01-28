from odoo import models, fields, api
from odoo.exceptions import ValidationError

class ImportLogistics(models.Model):
    _name = 'import.logistics'
    _description = 'Logistik Gudang PLB'
    _rec_name = 'vehicle_no'
    _order = 'date_activity desc'

    job_id = fields.Many2one('import.job', string='Job Referensi', required=True, ondelete='cascade')
    
    activity_type = fields.Selection([
        ('in', 'Gate In (Masuk)'),
        ('strip', 'Stripping/Bongkar'),
        ('stuff', 'Stuffing/Muat'),
        ('out', 'Gate Out (Keluar)'),
    ], string="Jenis Aktivitas", required=True)
    
    vehicle_no = fields.Char('No Polisi Truk', required=True)
    driver_name = fields.Char('Nama Supir')
    
    # PERBAIKAN: Link ke Tabel Kontainer Job
    # Domain memastikan user cuma bisa pilih kontainer milik Job ini
    container_id = fields.Many2one('import.job.container', string='Nomor Kontainer', 
                                   domain="[('job_id', '=', job_id)]")
    
    date_activity = fields.Datetime('Waktu', default=fields.Datetime.now, required=True)
    notes = fields.Text('Catatan Gudang')
    
    state = fields.Selection([
        ('draft', 'Draft'), 
        ('done', 'Selesai')
    ], default='draft', string='Status')

    def action_confirm(self):
        for rec in self:
            # ==========================================================
            # 1. VALIDASI KEAMANAN (KHUSUS GATE OUT)
            # ==========================================================
            if rec.activity_type == 'out':
                # Cek apakah Job sudah SPPB atau Paid
                if rec.job_id.state not in ['done', 'sppb', 'paid']:
                    raise ValidationError(
                        f"DILARANG KELUAR! Job {rec.job_id.name} statusnya masih '{rec.job_id.state}'.\n"
                        "Pastikan Pajak Lunas dan SPPB terbit sebelum konfirmasi Gate Out."
                    )

            # ==========================================================
            # 2. [UPDATE BARU] ISI TANGGAL TRACKING DI KONTAINER
            # ==========================================================
            # Ini logic penting agar kontainer pindah status di Dashboard Logistik
            if rec.container_id:
                if rec.activity_type == 'out':
                    # Isi Tgl Gate Out di Master Kontainer
                    rec.container_id.date_gate_out = rec.date_activity
                    
                elif rec.activity_type == 'in':
                    # Isi Tgl Gate In Gudang di Master Kontainer
                    rec.container_id.date_gate_in_dest = rec.date_activity
                    
                elif rec.activity_type == 'strip':
                    # Isi Tgl Bongkar di Master Kontainer
                    rec.container_id.date_stripping = rec.date_activity

            # ==========================================================
            # 3. UPDATE STATUS LOGISTIK SENDIRI
            # ==========================================================
            rec.write({'state': 'done'})

            # ==========================================================
            # 4. OTOMATIS CLOSE JOB (JIKA GATE OUT)
            # ==========================================================
            if rec.activity_type == 'out':
                # Cek agar tidak spam log jika job sudah done sebelumnya
                if rec.job_id.state != 'done':
                    rec.job_id.write({'state': 'done'})
                    rec.job_id.message_post(
                        body=f"Gate Out Selesai. Truk {rec.vehicle_no} membawa kontainer keluar. Job set to Done."
                    )