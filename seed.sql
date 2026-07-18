-- QUICK TESTSING

CREATE ROLE analysts;
CREATE ROLE finance;
CREATE ROLE interns;

CREATE SCHEMA IF NOT EXISTS marts;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS payments;
CREATE SCHEMA IF NOT EXISTS sandbox;

CREATE TABLE IF NOT EXISTS public.patients (
    id SERIAL PRIMARY KEY,
    name TEXT,
    nin TEXT,
    phone TEXT
);

CREATE TABLE IF NOT EXISTS public.users (
    id SERIAL PRIMARY KEY,
    email TEXT,
    phone_number TEXT
);
