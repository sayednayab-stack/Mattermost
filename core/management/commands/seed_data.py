from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta

from core.models import (
    StaffUser, IrropsEvent, ChannelMap, PaxSession
)


class Command(BaseCommand):
    help = "Seed the database with sample development data"

    def handle(self, *args, **options):
        if not settings.DEBUG:
            self.stdout.write("Not in DEBUG mode. Skipping.")
            return

        # ── Create additional staff users ──
        staff_data = [
            {
                "email": "sarah.chen@qatar.com",
                "first_name": "Sarah",
                "last_name": "Chen",
                "role": "AIRLINE_OCC",
                "company": "Qatar Airways",
                "password": "staff123",
            },
            {
                "email": "david.okafor@novotel.com",
                "first_name": "David",
                "last_name": "Okafor",
                "role": "HOTEL",
                "company": "Novotel Dubai",
                "password": "staff123",
            },
            {
                "email": "marco.rossi@transport.com",
                "first_name": "Marco",
                "last_name": "Rossi",
                "role": "TRANSPORT",
                "company": "DXB Transport Services",
                "password": "staff123",
            },
            {
                "email": "emma.williams@crew.com",
                "first_name": "Emma",
                "last_name": "Williams",
                "role": "CREW",
                "company": "Qatar Airways",
                "password": "staff123",
            },
        ]

        created_staff = []
        for data in staff_data:
            user, created = StaffUser.objects.get_or_create(
                email=data["email"],
                defaults={
                    "first_name": data["first_name"],
                    "last_name": data["last_name"],
                    "role": data["role"],
                    "company": data["company"],
                    "status": StaffUser.StatusChoices.ACTIVE,
                },
            )
            if created:
                user.set_password(data["password"])
                user.save(update_fields=["password"])
                created_staff.append(data["email"])

        if created_staff:
            self.stdout.write(
                self.style.SUCCESS(f"Created staff: {', '.join(created_staff)}")
            )
        else:
            self.stdout.write("Staff users already exist.")

        # ── Create a sample event ──
        event_id = "IRROPS-2025-05-28-QR714"
        event, created = IrropsEvent.objects.get_or_create(
            id=event_id,
            defaults={
                "flight_number": "QR714",
                "origin": "DXB",
                "destination": "LHR",
                "airline": "Qatar Airways",
                "cancellation_reason": "Severe weather at London Heathrow",
                "pax_count": 247,
                "vip_count": 12,
                "status": IrropsEvent.StatusChoices.ACTIVE,
            },
        )
        if created:
            self.stdout.write(self.style.SUCCESS(f"Created event: {event_id}"))
        else:
            self.stdout.write("Sample event already exists.")

        # ── Create channel mappings (simulated, no Mattermost needed) ──
        channel_data = [
            ("OPS_AIRLINE", f"mm_ch_airline_{event_id}"),
            ("OPS_HOTEL", f"mm_ch_hotel_{event_id}"),
            ("OPS_TRANSPORT", f"mm_ch_transport_{event_id}"),
            ("OPS_CREW", f"mm_ch_crew_{event_id}"),
            ("BROADCAST", f"mm_ch_broadcast_{event_id}"),
        ]

        created_channels = []
        for ch_type, mm_id in channel_data:
            ch_map, created = ChannelMap.objects.get_or_create(
                event=event,
                channel_type=ch_type,
                defaults={
                    "mattermost_channel_id": mm_id,
                    "channel_name": f"{ch_type.lower().replace('_', '-')}-qr714-20250528",
                },
            )
            if created:
                created_channels.append(ch_type)

        if created_channels:
            self.stdout.write(
                self.style.SUCCESS(f"Created channels: {', '.join(created_channels)}")
            )
        else:
            self.stdout.write("Channel mappings already exist.")

        # ── Create a sample PAX session ──
        pax, created = PaxSession.objects.get_or_create(
            pnr="QKL7RM",
            defaults={
                "first_name": "Amit",
                "last_name": "Mehta",
                "flight": "QR714",
                "event": event,
                "source": "WEB",
                "status": PaxSession.StatusChoices.ACTIVE,
                "expires_at": timezone.now() + timedelta(days=7),
            },
        )
        if created:
            self.stdout.write(
                self.style.SUCCESS(f"Created PAX session: {pax.pnr} (Amit Mehta)")
            )
        else:
            self.stdout.write("Sample PAX session already exists.")

        self.stdout.write(self.style.SUCCESS("Seed data complete!"))
