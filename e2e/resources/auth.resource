*** Settings ***
Documentation     Page object: login and registration screens, drawer logout.
Resource          common.resource

*** Keywords ***
Open Login Page
    Open Mobile Context
    Open App    /login

Open Register Page
    Open Mobile Context
    Open App    /register

Fill Login Form
    [Arguments]    ${email}    ${password}
    Fill Tid    auth-email    ${email}
    Fill Tid    auth-password    ${password}

Fill Register Form
    [Arguments]    ${name}    ${email}    ${password}
    Fill Tid    auth-name    ${name}
    Fill Tid    auth-email    ${email}
    Fill Tid    auth-password    ${password}

Submit Auth Form
    Click Tid    auth-submit

Auth Error Should Be Shown
    Wait For Elements State    css=[role="alert"]    visible    timeout=8s

Log In Through The Form
    [Arguments]    ${email}    ${password}=${PASSWORD}
    Fill Login Form    ${email}    ${password}
    Submit Auth Form

Log Out From The Drawer
    Click Tid    nav-menu
    Tid Should Be Visible    drawer
    Click Tid    drawer-logout
    Path Should Be    /login

Open Privacy Page
    Open Mobile Context
    Open App    /privacy
