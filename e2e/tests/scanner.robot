*** Settings ***
Documentation     Barcode scanner. The camera is a Chromium fake device; barcodes are decoded from a generated PNG
...               "picked from the gallery". Open Food Facts is unreachable on purpose (see run.ps1), so only the local
...               catalog and the mocked AI web lookup can answer.
Resource          ../resources/scanner.resource
Resource          ../resources/diary.resource
Resource          ../resources/products.resource
Resource          ../resources/antonia.resource
Suite Setup       Open Mobile Browser
Suite Teardown    Close Browser
Test Setup        Start As Onboarded User
Test Teardown     End Test Session
Force Tags        scanner

*** Test Cases ***
Scanner Should Find A Product By Its Barcode And Add It To The Diary
    [Tags]    smoke
    ${code}=    Ean13    482
    ${body}=    Create Dictionary    title=Протеїновий батончик E2E    barcode=${code}
    ...    per100=${{ {'calories': 380, 'proteins': 30, 'fats': 12, 'carbohydrates': 35} }}
    Api Post    /api/products    ${body}
    Diary Should Be Open
    Open Scanner
    Scan Barcode Image    ${code}
    Product Sheet Should Show    Протеїновий батончик E2E
    Fill Tid    sheet-grams    50
    Click Tid    sheet-add
    Tid Should Be Gone    product-sheet
    Eaten Calories Should Be    190
    ${today}=    Kyiv Today
    ${diary}=    Api Get    /api/diary/${today}
    Should Be Equal As Integers    ${diary}[totals][calories]    190
    Body Scroll Should Be Unlocked

Scanner Should Offer To Create A Product For An Unknown Barcode
    ${code}=    Ean13    480
    Diary Should Be Open
    Open Scanner
    Scan Barcode Image    ${code}
    Tid Should Be Visible    scan-missing    20s
    Click Tid    scan-create-manual
    Tid Should Be Visible    product-form
    Get Property    ${{ 'css=[data-testid="pf-barcode"]' }}    value    ==    ${code}
    Fill Product Form    Нова знахідка    210    5    7    30
    Click Tid    pf-save
    Product Sheet Should Show    Нова знахідка
    ${mine}=    Api Get    /api/products/mine
    Should Be Equal    ${mine}[0][barcode]    ${code}

Scanner Should Estimate An Unknown Barcode With The Web Lookup Of Antonia
    ${code}=    Ean13    4829
    Diary Should Be Open
    Open Scanner
    Scan Barcode Image    ${code}
    Product Sheet Should Show    Йогурт грецький
    Wait For Elements State    css=[data-testid="product-sheet"] >> text=Знайдено в інтернеті    visible    timeout=5s
    ${calls}=    Mock Requests
    ${lookups}=    Evaluate    [c for c in $calls if c.get('kind') == 'web_lookup']
    Should Not Be Empty    ${lookups}

Scanner Should Close With The Browser Back Button
    Diary Should Be Open
    Open Scanner
    Go Back
    Tid Should Be Gone    scanner
    Body Scroll Should Be Unlocked
    Path Should Be    /

A Photo From The Scanner Should Be Sent To Antonia
    Diary Should Be Open
    Open Scanner
    Wait For Elements State    css=[data-testid="scanner"] video    attached    timeout=10s
    Sleep    1500ms
    Click Tid    scanner-shutter
    Antonia Sheet Should Be Open
    Wait For Elements State    css=[data-testid="chat-user-msg"] img    visible    timeout=15s
    Antonia Should Have Replied    Бачу фото
