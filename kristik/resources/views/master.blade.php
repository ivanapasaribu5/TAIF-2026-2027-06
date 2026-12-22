<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta http-equiv="X-UA-Compatible" content="ie=edge">

    @yield('title')
    
    <link rel="icon" href="{{asset('img/favicon.ico')}}">
    <link rel="stylesheet" href="https://maxst.icons8.com/vue-static/landings/line-awesome/line-awesome/1.3.0/css/line-awesome.min.css">
    {{-- <link href="{{ asset('theme/inspinia/font-awesome/css/font-awesome.css') }}" rel="stylesheet" type="text/css"> --}}
    <link href="{{ asset('theme/inspinia/css/plugins/iCheck/custom.css') }}" rel="stylesheet" type="text/css">
    <link href="{{ asset('css/style.css') }}" rel="stylesheet" type="text/css">
    <link href="{{ asset('inspinia/css/bootstrap.min.css') }}" rel="stylesheet">
    <link href="{{ asset('inspinia/css/animate.css') }}" rel="stylesheet">
    <link href="{{ asset('inspinia/css/style.css') }}" rel="stylesheet">
    {{-- <link href="http://webapplayers.com/inspinia_admin-v2.9.3/css/bootstrap.min.css" rel="stylesheet" type="text/css"> --}}
    {{-- <link href="http://webapplayers.com/inspinia_admin-v2.9.3/css/animate.css" rel="stylesheet" type="text/css"> --}}
    {{-- <link href="http://webapplayers.com/inspinia_admin-v2.9.3/css/style.css" rel="stylesheet" type="text/css"> --}}
    
    @yield('head-script')
    
    @yield('style')
    <style>
        body {
            background-color: #343a46;
            font-family: -apple-system, BlinkMacSystemFont, Roboto, Oxygen, Ubuntu, Cantarell, 'Open Sans', 'Helvetica Neue', sans-serif;
        }
        .nav.auth-btn>li>a {
            padding: .375rem .75rem;
        }
    </style>
</head>
<body data-url="{{ config('app.url') }}">
    @yield('content')
    
    <!-- Mainly scripts -->
    <script src="{{ asset('inspinia/js/jquery-3.1.1.min.js') }}"></script>
    <script src="{{ asset('inspinia/js/bootstrap.js') }}"></script>
    <script src="{{ asset('inspinia/js/jquery.metisMenu.js') }}"></script>
    <script src="{{ asset('inspinia/js/jquery.slimscroll.min.js') }}"></script>
    
    <!-- Custom and plugin javascript -->
    <script src="{{ asset('inspinia/js/inspinia.js') }}"></script>
    <script src="{{ asset('inspinia/js/pace.min.js') }}"></script>
    
    <script src="https://cdnjs.cloudflare.com/ajax/libs/popper.js/2.5.4/umd/popper.min.js"></script>
    {{-- <script src="http://webapplayers.com/inspinia_admin-v2.9.3/js/jquery-3.1.1.min.js"></script> --}}
    {{-- <script src="http://webapplayers.com/inspinia_admin-v2.9.3/js/bootstrap.js"></script> --}}
    {{-- <script src="http://webapplayers.com/inspinia_admin-v2.9.3/js/plugins/metisMenu/jquery.metisMenu.js"></script> --}}
    {{-- <script src="http://webapplayers.com/inspinia_admin-v2.9.3/js/plugins/slimscroll/jquery.slimscroll.min.js"></script> --}}
    
    {{-- <script src="http://webapplayers.com/inspinia_admin-v2.9.3/js/inspinia.js"></script> --}}
    {{-- <script src="http://webapplayers.com/inspinia_admin-v2.9.3/js/plugins/pace/pace.min.js"></script> --}}
    
    @yield('script')
</body>
</html>