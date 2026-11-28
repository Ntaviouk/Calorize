*** Settings ***
Documentation     Page object: navigation drawer, profile, data export, AI assistant settings.
Resource          common.resource

*** Variables ***
@{EXPORT_KEYS}    exported_at    account    profile    health_settings    subscription    notification_preferences
...               food_intake    weight_logs    water_logs    daily_water    body_measurements    activity_logs
...               health_daily_metrics    peptide_logs    memory_facts    products_created    reviews

*** Keywords ***
Open Drawer
    Click Tid    nav-menu
    Tid Should Be Visible    drawer

Go To Drawer Section
    [Arguments]    ${path}
    Open Drawer
    Click    css=[data-testid="drawer-link-${path}"]
    Path Should Be    ${path}
    Tid Should Be Gone    drawer

Open Profile
    Open App    /profile
    Tid Should Be Visible    profile-language

Current Theme Should Be
    [Arguments]    ${theme}
    Wait Until Keyword Succeeds    5s    200ms    Document Theme Equals    ${theme}

Document Theme Equals
    [Arguments]    ${theme}
    ${actual}=    Get Attribute    html    data-theme
    Should Be Equal    ${actual}    ${theme}

Document Language Should Be
    [Arguments]    ${lang}
    Wait Until Keyword Succeeds    5s    200ms    Document Language Equals    ${lang}

Document Language Equals
    [Arguments]    ${lang}
    ${actual}=    Get Attribute    html    lang
    Should Be Equal    ${actual}    ${lang}

Confirm Dialog
    Tid Should Be Visible    confirm-dialog
    Click Tid    confirm-ok

Confirm Dialog Twice
    [Documentation]    Account deletion asks twice; the second dialog replaces the first one.
    Confirm Dialog
    Sleep    600ms
    Confirm Dialog
