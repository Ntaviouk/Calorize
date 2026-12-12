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

A Photo From The Scanner Should Be Attached And Sent With A Comment
    Diary Should Be Open
    ${before}=    Chat Call Count
    Take Scanner Photo
    Tid Should Be Visible    composer-attachment
    Antonia Sheet Should Be Closed
    ${now}=    Chat Call Count
    Should Be Equal As Integers    ${now}    ${before}
    Fill Tid    composer-input    з'їв 1/3 порції
    Click Tid    composer-send
    Antonia Sheet Should Be Open
    Wait For Elements State    css=[data-testid="chat-user-msg"] img    visible    timeout=15s
    Wait For Elements State    css=[data-testid="chat-user-msg"]:has-text("з'їв 1/3 порції")    visible    timeout=15s
    Antonia Should Have Replied    Врахувала уточнення
    Tid Should Be Gone    composer-attachment
    ${calls}=    Mock Requests
    ${chat}=    Evaluate    [c for c in $calls if c.get('kind') == 'chat']
    Should Be True    ${chat}[-1][has_image]
    Should Contain    ${chat}[-1][text]    з'їв 1/3 порції

An Attached Photo Should Be Sendable Without A Comment
    Diary Should Be Open
    Take Scanner Photo
    Click Tid    composer-send
    Wait For Elements State    css=[data-testid="chat-user-msg"] img    visible    timeout=15s
    Antonia Should Have Replied    Бачу фото
    Tid Should Be Gone    composer-attachment

An Attached Photo Should Be Removable Before Sending
    Diary Should Be Open
    ${before}=    Chat Call Count
    Take Scanner Photo
    Tid Should Be Visible    composer-attachment
    Click Tid    composer-attachment-remove
    Tid Should Be Gone    composer-attachment
    Tid Should Be Visible    composer-mic
    ${now}=    Chat Call Count
    Should Be Equal As Integers    ${now}    ${before}

An Attached Photo Should Stay In The Composer When The Chat Is Opened
    Diary Should Be Open
    Take Scanner Photo
    Tid Should Be Visible    composer-attachment
    Click Tid    composer-expand
    Path Should Be    /chat
    Tid Should Be Visible    composer-attachment

Several Photos Should Be Attached And Sent In One Message
    Diary Should Be Open
    Pick Gallery Photos    3
    Wait For Elements State    css=[data-testid="composer-attachment"] >> nth=2    visible    timeout=15s
    ${count}=    Get Element Count    css=[data-testid="composer-attachment"]
    Should Be Equal As Integers    ${count}    3
    Click    css=[data-testid="composer-attachment-remove"] >> nth=0
    ${count}=    Get Element Count    css=[data-testid="composer-attachment"]
    Should Be Equal As Integers    ${count}    2
    Click Tid    composer-send
    Wait For Elements State    css=[data-testid="chat-user-images"] img >> nth=1    visible    timeout=15s
    Antonia Should Have Replied    Бачу фото
    ${imgs}=    Get Element Count    css=[data-testid="chat-user-images"] img
    Should Be Equal As Integers    ${imgs}    2
    Tid Should Be Gone    composer-attachment
    ${calls}=    Mock Requests
    ${chat}=    Evaluate    [c for c in $calls if c.get('kind') == 'chat']
    Should Be Equal As Integers    ${chat}[-1][image_count]    2

No More Than Five Photos Should Be Attached To One Message
    Diary Should Be Open
    Pick Gallery Photos    6
    Wait For Elements State    css=[data-testid="composer-attachment"] >> nth=4    visible    timeout=15s
    ${count}=    Get Element Count    css=[data-testid="composer-attachment"]
    Should Be Equal As Integers    ${count}    5

Dropped Image Files Should Be Attached To The Composer
    Diary Should Be Open
    Drag Images Over Page    3
    Tid Should Be Visible    drop-zone
    Drop Dragged Images
    Tid Should Be Gone    drop-zone
    Wait For Elements State    css=[data-testid="composer-attachment"] >> nth=2    visible    timeout=15s
    ${count}=    Get Element Count    css=[data-testid="composer-attachment"]
    Should Be Equal As Integers    ${count}    3
