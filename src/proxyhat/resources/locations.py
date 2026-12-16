"""Targeting catalogue: countries, regions, cities, ISPs and zip codes the gateway can route to.

Every list takes ``limit`` (1-500, default 100) and ``offset``; ``result.meta["has_more"]`` says
whether another page exists. ``connection_type`` is ``"residential"`` (default) or ``"mobile"``.
The ``code`` of each item is the token to put in a proxy username or descriptor.
"""

from __future__ import annotations

from typing import Any

from proxyhat._resource import AsyncResource, ListResult, Req, SyncResource, compact, to_list
from proxyhat.types.locations import ISP, City, Country, Region, Zipcode


def _params(
    *,
    name: str | None = None,
    code: str | None = None,
    connection_type: str | None = None,
    availability: str | None = None,
    country_code: str | None = None,
    region_code: str | None = None,
    city_code: str | None = None,
    limit: int | None = None,
    offset: int | None = None,
) -> dict[str, Any]:
    return compact(
        name=name,
        code=code,
        connection_type=connection_type,
        availability=availability,
        country__code=country_code,
        region__code=region_code,
        city__code=city_code,
        limit=limit,
        offset=offset,
    )


class LocationsResource(SyncResource):
    def countries(
        self,
        *,
        name: str | None = None,
        code: str | None = None,
        connection_type: str | None = None,
        availability: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> ListResult[Country]:
        params = _params(
            name=name, code=code, connection_type=connection_type, availability=availability, limit=limit, offset=offset
        )
        return self._send(Req("GET", "/locations/countries", to_list(Country.from_dict), params=params))

    def regions(
        self,
        *,
        country_code: str | None = None,
        name: str | None = None,
        code: str | None = None,
        connection_type: str | None = None,
        availability: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> ListResult[Region]:
        params = _params(
            country_code=country_code,
            name=name,
            code=code,
            connection_type=connection_type,
            availability=availability,
            limit=limit,
            offset=offset,
        )
        return self._send(Req("GET", "/locations/regions", to_list(Region.from_dict), params=params))

    def cities(
        self,
        *,
        country_code: str | None = None,
        region_code: str | None = None,
        name: str | None = None,
        code: str | None = None,
        connection_type: str | None = None,
        availability: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> ListResult[City]:
        """Cities; each carries ``region_code``, which the gateway needs alongside the city."""
        params = _params(
            country_code=country_code,
            region_code=region_code,
            name=name,
            code=code,
            connection_type=connection_type,
            availability=availability,
            limit=limit,
            offset=offset,
        )
        return self._send(Req("GET", "/locations/cities", to_list(City.from_dict), params=params))

    def isps(
        self,
        *,
        country_code: str | None = None,
        region_code: str | None = None,
        city_code: str | None = None,
        name: str | None = None,
        code: str | None = None,
        connection_type: str | None = None,
        availability: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> ListResult[ISP]:
        params = _params(
            country_code=country_code,
            region_code=region_code,
            city_code=city_code,
            name=name,
            code=code,
            connection_type=connection_type,
            availability=availability,
            limit=limit,
            offset=offset,
        )
        return self._send(Req("GET", "/locations/isps", to_list(ISP.from_dict), params=params))

    def zipcodes(
        self,
        *,
        country_code: str | None = None,
        region_code: str | None = None,
        city_code: str | None = None,
        code: str | None = None,
        connection_type: str | None = None,
        availability: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> ListResult[Zipcode]:
        """Zip codes; ``code`` matches one zip. The gateway username has no zip token."""
        params = _params(
            country_code=country_code,
            region_code=region_code,
            city_code=city_code,
            code=code,
            connection_type=connection_type,
            availability=availability,
            limit=limit,
            offset=offset,
        )
        return self._send(Req("GET", "/locations/zipcodes", to_list(Zipcode.from_dict), params=params))


# --- async twins: generated by scripts/gen_async.py, do not edit below ---


class AsyncLocationsResource(AsyncResource):
    async def countries(
        self,
        *,
        name: str | None = None,
        code: str | None = None,
        connection_type: str | None = None,
        availability: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> ListResult[Country]:
        params = _params(
            name=name, code=code, connection_type=connection_type, availability=availability, limit=limit, offset=offset
        )
        return await self._send(Req("GET", "/locations/countries", to_list(Country.from_dict), params=params))

    async def regions(
        self,
        *,
        country_code: str | None = None,
        name: str | None = None,
        code: str | None = None,
        connection_type: str | None = None,
        availability: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> ListResult[Region]:
        params = _params(
            country_code=country_code,
            name=name,
            code=code,
            connection_type=connection_type,
            availability=availability,
            limit=limit,
            offset=offset,
        )
        return await self._send(Req("GET", "/locations/regions", to_list(Region.from_dict), params=params))

    async def cities(
        self,
        *,
        country_code: str | None = None,
        region_code: str | None = None,
        name: str | None = None,
        code: str | None = None,
        connection_type: str | None = None,
        availability: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> ListResult[City]:
        """Cities; each carries ``region_code``, which the gateway needs alongside the city."""
        params = _params(
            country_code=country_code,
            region_code=region_code,
            name=name,
            code=code,
            connection_type=connection_type,
            availability=availability,
            limit=limit,
            offset=offset,
        )
        return await self._send(Req("GET", "/locations/cities", to_list(City.from_dict), params=params))

    async def isps(
        self,
        *,
        country_code: str | None = None,
        region_code: str | None = None,
        city_code: str | None = None,
        name: str | None = None,
        code: str | None = None,
        connection_type: str | None = None,
        availability: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> ListResult[ISP]:
        params = _params(
            country_code=country_code,
            region_code=region_code,
            city_code=city_code,
            name=name,
            code=code,
            connection_type=connection_type,
            availability=availability,
            limit=limit,
            offset=offset,
        )
        return await self._send(Req("GET", "/locations/isps", to_list(ISP.from_dict), params=params))

    async def zipcodes(
        self,
        *,
        country_code: str | None = None,
        region_code: str | None = None,
        city_code: str | None = None,
        code: str | None = None,
        connection_type: str | None = None,
        availability: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> ListResult[Zipcode]:
        """Zip codes; ``code`` matches one zip. The gateway username has no zip token."""
        params = _params(
            country_code=country_code,
            region_code=region_code,
            city_code=city_code,
            code=code,
            connection_type=connection_type,
            availability=availability,
            limit=limit,
            offset=offset,
        )
        return await self._send(Req("GET", "/locations/zipcodes", to_list(Zipcode.from_dict), params=params))
