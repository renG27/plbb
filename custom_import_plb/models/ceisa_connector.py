from odoo import models, fields, api, _
from odoo.exceptions import UserError
import random
import json
import logging

_logger = logging.getLogger(__name__)

class CeisaConnector(models.AbstractModel):
    _name = 'ceisa.connector'
    _description = 'Logic Penghubung Odoo ke Ceisa (API Logic)'

    def test_connection(self):
        config = self.env['ir.config_parameter'].sudo()
        mode = config.get_param('import.ceisa_mode')
        url = config.get_param('import.ceisa_url')
        
        # [NEW] Logic Mode Manual: Langsung tolak koneksi
        if mode == 'manual':
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Mode Manual Aktif',
                    'message': "Sistem sedang dalam Mode Manual (Offline). Koneksi API dimatikan.",
                    'type': 'warning',
                    'sticky': False,
                }
            }

        # Simulasi Logic Koneksi
        msg = ""
        if mode == 'demo':
            msg = f"MODE DEMO: Koneksi Virtual ke {url} Berhasil."
        else:
            msg = f"Mencoba ping ke {url}... (Logic request belum aktif)"

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Test Connection Result',
                'message': msg,
                'type': 'success',
                'sticky': False,
            }
        }

    def send_document(self, job):
        """ Fungsi untuk mengirim JSON Job ke API Ceisa """
        config = self.env['ir.config_parameter'].sudo()
        mode = config.get_param('import.ceisa_mode')
        
        # [NEW] Safety Guard: Jika Manual, jangan kirim apapun (Return Dummy)
        if mode == 'manual':
            return {
                'status': 'MANUAL',
                'message': 'Mode Manual Aktif. Data tidak dikirim ke API.',
                'ticket': '-'
            }

        # Validasi Dasar sebelum kirim
        if not job.aju_number:
            raise UserError("Nomor Aju belum digenerate!")
        if not job.line_ids:
            raise UserError("Detail barang masih kosong!")

        # 1. BUILD JSON PAYLOAD (Sesuai Schema CEISA)
        payload = {
            "kodeDokumen": job.doc_type,
            "nomorAju": job.aju_number,
            "asalData": "S",
            "header": {
                "importir": job.importir_id.npwp if job.importir_id else "",
                "kantor": job.office_id.code,
                "cif": job.cif_total,
                "bruto": job.bruto_total,
                "netto": job.netto_total,
            },
            "barang": [] # Nanti diisi looping line_ids
        }

        # 2. SEND PROCESS
        if mode == 'demo':
            # --- MOCKING RESPONSE (Pura-pura sukses) ---
            return {
                'status': 'OK',
                'message': 'Data berhasil diterima (DEMO RESPONSE)',
                'ticket': f'T-{random.randint(10000,99999)}',
                'billing_simulated': f'820{random.randint(100000000000, 999999999999)}'
            }
        else:
            # --- LIVE REQUEST (Placeholder) ---
            # response = requests.post(url, json=payload, headers=headers)
            raise UserError("Fitur Live Connection masih dalam tahap development. Gunakan Mode Demo.")