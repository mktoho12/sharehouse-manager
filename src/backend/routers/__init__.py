"""
routers パッケージ — FastAPI ルーター群

各モジュールが担当するプレフィックス:
  auth       /auth/*
  dashboard  /
  properties /properties/*
  rooms      /rooms/*, /properties/{id}/rooms/*
  tenants    /tenants/*
  rent       /rent/*
  finance    /finance/*
  system     /system/*
  api        /api/*  (JSON API 専用)
"""
