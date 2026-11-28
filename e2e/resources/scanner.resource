*** Settings ***
Documentation     Page object: barcode scanner. The camera is a fake device, so barcodes are read from a PNG that is
...               "picked from the gallery" (the scanner decodes it with the same zxing reader it uses for the video).
Resource          common.resource

*** Keywords ***
Open Scanner
    Click Tid    composer-camera
    Tid Should Be Visible    scanner

Scan Barcode Image
    [Arguments]    ${code}
    ${path}=    Create Barcode Image    ${code}    ${OUTPUT DIR}${/}barcodes${/}${code}.png
    Upload File By Selector    ${{ 'css=[data-testid="scanner-gallery-input"]' }}    ${path}

Product Sheet Should Show
    [Arguments]    ${title}
    Tid Should Be Visible    product-sheet    20s
    Wait For Elements State    css=[data-testid="product-sheet"] >> text=${title}    visible    timeout=10s

Take Scanner Photo
    [Documentation]    Opens the scanner and presses the shutter; the picture is attached to the composer, not sent.
    Open Scanner
    Wait For Elements State    css=[data-testid="scanner"] video    attached    timeout=10s
    Sleep    1500ms
    Click Tid    scanner-shutter
    Tid Should Be Gone    scanner
    Tid Should Be Visible    composer-attachment    15s

Chat Call Count
    [Documentation]    How many chat requests the fake AI server has received so far.
    ${calls}=    Mock Requests
    ${chat}=    Evaluate    [c for c in $calls if c.get('kind') == 'chat']
    ${n}=    Get Length    ${chat}
    RETURN    ${n}
