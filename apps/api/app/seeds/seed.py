from ..database import SessionLocal, create_tables
from ..models.user import User
from ..models.company import Company
from ..core.security import hash_password

def seed():
    create_tables()
    db = SessionLocal()
    try:
        if db.query(User).count() == 0:
            owner = User(email="admin@tenderpro.local", hashed_password=hash_password("Admin123!"), full_name="MTS Owner", role="owner")
            db.add(owner)
            db.commit()
            db.refresh(owner)
            print(f"✓ Seeded owner: {owner.email} / Admin123!  ({owner.id})")

            # seed sample company
            company = Company(
                owner_id=owner.id,
                registered_name="MTS Investment CC",
                trading_name="MTS TenderPro",
                registration_number="CC/2020/01234",
                company_type="Close Corporation",
                physical_address="Windhoek, Khomas Region, Namibia",
                contact_email="info@mts-tenderpro.na",
                contact_phone="+264 61 123 456",
                tin="1234567890",
                vat_number="VAT 9876543",
                vat_status="Registered",
                industries="Supply, Construction, Services",
                product_categories="Office Supplies, Medical Equipment, Building Materials",
                services="Supply and Delivery, Installation",
                areas_of_operation="Khomas, Erongo, Oshana, Nationwide",
            )
            db.add(company)
            db.commit()
            print(f"✓ Seeded company: {company.registered_name} ({company.id})")
        else:
            print("Seed skipped — users already exist")
    finally:
        db.close()

if __name__ == "__main__":
    seed()
