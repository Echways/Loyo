import re
from datetime import UTC, timedelta
from decimal import Decimal

from nalogo import Client

from loyo.services.purchases import now
from loyo.storage.models.purchase import PurchaseHistory, TaxReceipt


class ReceiptError(ValueError):
    pass


def check_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", value):
        raise ReceiptError("Проверьте ID чека.")


def validate_existing(info, order, inn, number):
    items = info.get("services") or []
    if (
        str(info.get("inn")) != inn
        or info.get("receiptId") != number
        or info.get("cancelled")
        or info.get("cancellationInfo")
        or info.get("cancelledAt")
        or Decimal(str(info.get("totalAmount", 0))) != order.price
        or len(items) != 1
        or items[0].get("name") != order.product_title
        or Decimal(str(items[0].get("quantity", 0))) != 1
    ):
        raise ReceiptError("Чек не подходит. Сверьте продавца, товар и сумму.")


class Receipts:
    def __init__(self, sessions, settings):
        self.sessions = sessions
        self.inn = settings.NALOGO_INN.get_secret_value()
        self.password = settings.NALOGO_PASSWORD
        self.products = set(settings.NALOGO_CASH_PRODUCTS.split())

    @property
    def enabled(self):
        return bool(
            re.fullmatch("[0-9]{12}", self.inn) and self.password.get_secret_value()
        )

    async def order(self, ref):
        async with self.sessions() as s:
            order = await s.get(PurchaseHistory, ref)
        if not (
            self.enabled
            and order
            and order.status == "confirmed"
            and order.user_id
            and order.confirmed_at
            and order.product_title
            and order.price
            and order.price > 0
        ):
            raise ReceiptError("Нужна подтверждённая покупка с оплатой.")
        return order

    async def process(self, ref, admin, *, existing=None, issue=False):
        order = await self.order(ref)
        if existing is not None:
            check_id(existing)
        if issue and (existing is not None or order.product_id not in self.products):
            raise ReceiptError("Выпуск для этого товара отключён.")
        async with self.sessions() as s:
            prior = await s.get(TaxReceipt, ref)
        if prior and prior.inn != self.inn:
            raise ReceiptError("Проверьте ИНН продавца.")
        if prior and prior.receipt_id:
            if issue or (existing and existing != prior.receipt_id):
                raise ReceiptError("Чек уже привязан.")
            return order, self.link(prior.receipt_id)
        if not issue and not existing:
            raise ReceiptError("Чек не привязан. Сверьте данные в «Моём налоге».")
        if prior and (issue or now() - prior.requested_at < timedelta(minutes=2)):
            raise ReceiptError("Выпуск уже запрошен. Проверьте «Мой налог».")
        async with Client() as client:
            token = await client.create_new_access_token(
                self.inn, self.password.get_secret_value()
            )
            await client.authenticate(token)
            api = client.receipt()
            if api.user_inn != self.inn:
                raise ReceiptError("Проверьте ИНН продавца.")
            if issue:
                # Commit before the network call. Never replay an ambiguous POST.
                async with self.sessions.begin() as s:
                    s.add(
                        TaxReceipt(
                            purchase_id=ref,
                            inn=self.inn,
                            admin_id=admin,
                            requested_at=now(),
                        )
                    )
                result = await client.income().create(
                    order.product_title,
                    order.price,
                    operation_time=order.confirmed_at.replace(tzinfo=UTC),
                )
                number = result.get("approvedReceiptUuid")
                check_id(number)
            else:
                number = existing
                validate_existing(await api.json(number), order, self.inn, number)
            async with self.sessions.begin() as s:
                row = await s.get(TaxReceipt, ref, with_for_update=True)
                if row is None:
                    row = TaxReceipt(
                        purchase_id=ref,
                        inn=self.inn,
                        admin_id=admin,
                        requested_at=now(),
                    )
                    s.add(row)
                elif row.receipt_id or row.inn != self.inn or (not issue and not prior):
                    raise ReceiptError("Заявка изменилась. Проверьте чек.")
                row.receipt_id = number
        return order, self.link(number)

    def link(self, number):
        check_id(number)
        return f"https://lknpd.nalog.ru/api/receipt/{self.inn}/{number}/print"
